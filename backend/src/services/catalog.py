"""领号编目服务：连续空号发放、整段登记与借阅目录查询。

并发口径
- 用 ``allocation_locks`` 单例行锁（SELECT ... FOR UPDATE）把领号事务串行化，
  配合区间唯一占用，保证并发领号绝不撞号；不相交号段在各自事务内独立发放。
- 同一领号单以 ``request_key`` 幂等：重试直接返回原号段，不重复发号。

占用口径
- 已登记曲谱编号（score_registry）永久占用。
- 已领且未到期号段（number_claims 中 held 且 expires_at 未过）占用。
- 期满未登记的 held 单视为过期，号段可再次发放，且该单不能补登。
"""

import uuid
from datetime import UTC, datetime

from fastapi import HTTPException
from sqlalchemy import select, text

from src.config.settings import engine
from src.constants.workflow import (CLAIM_TTL_SECONDS, MAX_NUMBER, MAX_QUANTITY,
                                    MAX_REGISTRY_ROWS, MIN_NUMBER, ClaimStatus)
from src.models.tables import (allocation_locks, audit, number_claims,
                               score_registry)
from src.services.numbering import earliest_free_segment
from src.utils.time import utc_time

LOCK_NAME = 'number-allocation'


# --------------------------------------------------------------------------
# 基础校验与时间
# --------------------------------------------------------------------------
def _bounded_int(value, minimum, maximum, label):
    if type(value) is not int or not minimum <= value <= maximum:
        raise HTTPException(422, f'{label}必须为 {minimum} 至 {maximum} 之间的整数')
    return value


def _now():
    return datetime.now(UTC)


def _parse(stamp):
    return datetime.fromisoformat(stamp)


def is_expired(claim, now=None):
    """held 单据是否已过登记截止时间。registered 单永不过期。"""
    if claim['status'] != ClaimStatus.HELD:
        return False
    now = now or _now()
    return _parse(claim['expires_at']) <= now


def effective_status(claim, now=None):
    if claim['status'] == ClaimStatus.REGISTERED:
        return ClaimStatus.REGISTERED
    return ClaimStatus.EXPIRED if is_expired(claim, now) else ClaimStatus.HELD


# --------------------------------------------------------------------------
# 占用区间（集合查询，不逐页扫目录）
# --------------------------------------------------------------------------
def _registry_intervals(conn):
    """用窗口函数把离散的已登记编号归并成连续区间，只返回区间行。"""
    statement = text(
        """
        SELECT MIN(number) AS start_no, MAX(number) AS end_no
        FROM (
            SELECT number,
                   number - ROW_NUMBER() OVER (ORDER BY number) AS grp
            FROM score_registry
        ) t
        GROUP BY grp
        """)
    return [(row.start_no, row.end_no) for row in conn.execute(statement)]


def _held_claim_intervals(conn, now):
    """已领未到期号段，整段作为占用区间。"""
    rows = conn.execute(
        select(number_claims.c.start_no, number_claims.c.end_no)
        .where(number_claims.c.status == ClaimStatus.HELD,
               number_claims.c.expires_at > now)).all()
    return [(row.start_no, row.end_no) for row in rows]


def _occupied_intervals(conn, now):
    return _registry_intervals(conn) + _held_claim_intervals(conn, now)


def _ensure_lock_row(conn):
    exists = conn.execute(
        select(allocation_locks.c.id).where(allocation_locks.c.name == LOCK_NAME)).first()
    if not exists:
        conn.execute(allocation_locks.insert().values(name=LOCK_NAME))


# --------------------------------------------------------------------------
# 领号
# --------------------------------------------------------------------------
def create_claim(start_no, end_no, quantity, request_key, actor):
    start_no = _bounded_int(start_no, MIN_NUMBER, MAX_NUMBER, '起始编号')
    end_no = _bounded_int(end_no, MIN_NUMBER, MAX_NUMBER, '结束编号')
    quantity = _bounded_int(quantity, 1, MAX_QUANTITY, '领取个数')
    if start_no > end_no:
        raise HTTPException(422, '起始编号须小于或等于结束编号')
    if end_no - start_no + 1 < quantity:
        raise HTTPException(422, '起止编号区间内的编号数量不足，无法领取该个数')
    if not isinstance(request_key, str) or not 8 <= len(request_key) <= 36:
        raise HTTPException(422, '领号单幂等键 request_key 须为 8 至 36 位字符串')

    now = utc_time()
    with engine.begin() as conn:
        # 幂等：同一领号单重试，直接返回原号段，不再发号。
        existing = conn.execute(
            select(number_claims).where(number_claims.c.request_key == request_key)
        ).mappings().first()
        if existing is not None:
            claim = dict(existing)
            if not (claim['window_start'] == start_no and claim['window_end'] == end_no
                    and claim['quantity'] == quantity):
                raise HTTPException(409, '同一幂等键已用于参数不同的领号单')
            return _view(claim, _now()), True

        # 串行化领号事务，杜绝并发撞号。
        _ensure_lock_row(conn)
        conn.execute(
            select(allocation_locks).where(allocation_locks.c.name == LOCK_NAME)
            .with_for_update()).first()

        occupied = _occupied_intervals(conn, now)
        origin = earliest_free_segment(occupied, quantity, start_no, end_no)
        if origin is None:
            raise HTTPException(409, '该区间内没有足够的连续空号，无法领取')
        seg_end = origin + quantity - 1
        expires_at = utc_time(CLAIM_TTL_SECONDS)
        claim_id = conn.execute(number_claims.insert().values(
            request_key=request_key, window_start=start_no, window_end=end_no,
            start_no=origin, end_no=seg_end,
            quantity=quantity, status=ClaimStatus.HELD, owner=actor,
            expires_at=expires_at, created_at=now)).inserted_primary_key[0]
        conn.execute(audit.insert().values(
            actor=actor, action='allocate_numbers', reference=str(claim_id),
            created_at=now))
        claim = dict(conn.execute(
            select(number_claims).where(number_claims.c.id == claim_id)).mappings().one())
    return _view(claim, _now()), False


def list_claims(limit=100):
    with engine.connect() as conn:
        rows = conn.execute(
            select(number_claims).order_by(number_claims.c.id.desc()).limit(limit)
        ).mappings().all()
    now = _now()
    return [_view(dict(row), now) for row in rows]


def get_claim(claim_id):
    with engine.connect() as conn:
        row = conn.execute(
            select(number_claims).where(number_claims.c.id == claim_id)).mappings().first()
    if row is None:
        raise HTTPException(404, '找不到该领号单')
    return _view(dict(row), _now())


def _view(claim, now):
    status = effective_status(claim, now)
    return {
        'id': claim['id'],
        'request_key': claim['request_key'],
        'window_start': claim['window_start'],
        'window_end': claim['window_end'],
        'start_no': claim['start_no'],
        'end_no': claim['end_no'],
        'quantity': claim['quantity'],
        'status': status,
        'owner': claim['owner'],
        'expires_at': claim['expires_at'],
        'registered_at': claim['registered_at'],
        'created_at': claim['created_at'],
        'expired': status == ClaimStatus.EXPIRED,
    }


# --------------------------------------------------------------------------
# 整段登记
# --------------------------------------------------------------------------
def register_claim(claim_id, scores, actor):
    if not isinstance(scores, list) or not scores:
        raise HTTPException(422, '请提交整段曲谱登记明细数组')
    if len(scores) > MAX_REGISTRY_ROWS:
        raise HTTPException(422, f'单次登记最多 {MAX_REGISTRY_ROWS} 条')

    with engine.begin() as conn:
        claim = conn.execute(
            select(number_claims).where(number_claims.c.id == claim_id)
            .with_for_update()).mappings().first()
        if claim is None:
            raise HTTPException(404, '找不到该领号单')
        claim = dict(claim)
        if claim['status'] == ClaimStatus.REGISTERED:
            raise HTTPException(409, '该领号单已整段登记，不能重复登记')
        if is_expired(claim, _now()):
            raise HTTPException(409, '该领号单已过登记截止时间，不能补登')

        expected = set(range(claim['start_no'], claim['end_no'] + 1))
        seen = set()
        parsed = []
        for index, row in enumerate(scores, 1):
            if not isinstance(row, dict):
                raise HTTPException(422, f'第 {index} 条登记须为对象')
            number = _bounded_int(row.get('number'), MIN_NUMBER, MAX_NUMBER,
                                  f'第 {index} 条曲谱编号')
            if number not in expected:
                raise HTTPException(422, f'编号 {number} 不属于本领号单号段 '
                                         f'{claim["start_no"]} 至 {claim["end_no"]}')
            if number in seen:
                raise HTTPException(422, f'编号 {number} 在登记明细中重复')
            title = row.get('title')
            if not isinstance(title, str) or not 1 <= len(title.strip()) <= 120:
                raise HTTPException(422, f'编号 {number} 的谱名去除首尾空白后须为 1 至 120 字符')
            copies = _bounded_int(row.get('available_copies'), 0, 9999,
                                  f'编号 {number} 的可借份数')
            parsed.append((number, title.strip(), copies))
            seen.add(number)
        if seen != expected:
            missing = sorted(expected - seen)
            raise HTTPException(422, f'须整段登记，缺少编号：{", ".join(map(str, missing))}')

        now = utc_time()
        for number, title, copies in parsed:
            conn.execute(score_registry.insert().values(
                number=number, title=title, available_copies=copies,
                claim_id=claim_id, registrar=actor, created_at=now))
        conn.execute(number_claims.update().where(number_claims.c.id == claim_id).values(
            status=ClaimStatus.REGISTERED, registered_at=now))
        conn.execute(audit.insert().values(
            actor=actor, action='register_segment', reference=str(claim_id),
            created_at=now))
        refreshed = dict(conn.execute(
            select(number_claims).where(number_claims.c.id == claim_id)).mappings().one())
    return _view(refreshed, _now())


# --------------------------------------------------------------------------
# 借阅目录查询（整段登记后即可查到）
# --------------------------------------------------------------------------
def search_catalog(start_no, end_no):
    start_no = _bounded_int(start_no, MIN_NUMBER, MAX_NUMBER, '起始编号')
    end_no = _bounded_int(end_no, MIN_NUMBER, MAX_NUMBER, '结束编号')
    if start_no > end_no:
        raise HTTPException(422, '起始编号须小于或等于结束编号')
    with engine.connect() as conn:
        rows = conn.execute(
            select(score_registry).where(score_registry.c.number >= start_no,
                                         score_registry.c.number <= end_no)
            .order_by(score_registry.c.number)).mappings().all()
    items = [{
        'number': row['number'],
        'title': row['title'],
        'available_copies': row['available_copies'],
        'lending': '可拣配' if row['available_copies'] > 0 else '候补',
        'claim_id': row['claim_id'],
    } for row in rows]
    return {
        'range_start': start_no,
        'range_end': end_no,
        'total': len(items),
        'lendable': sum(1 for item in items if item['available_copies'] > 0),
        'items': items,
    }


def new_request_key():
    return str(uuid.uuid4())
