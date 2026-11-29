from sqlalchemy import func, select
from sqlalchemy.dialects.mysql import insert as mysql_insert
from sqlalchemy.dialects.postgresql import insert as postgres_insert

from src.config.settings import IS_MYSQL, engine
from src.constants.workflow import CLAIM_TTL_SECONDS, ClaimStatus, Role
from src.models.tables import (allocation_locks, audit, cases, evidence,
                               number_claims, runs, schema, score_registry, users)
from src.services.domain import SPEC
from src.services.security import hash_password
from src.utils.time import utc_time


def keep_existing(conn, table, key, values):
    if IS_MYSQL:
        statement = mysql_insert(table).values(**values).on_duplicate_key_update(id=table.c.id)
    else:
        statement = postgres_insert(table).values(**values).on_conflict_do_nothing(index_elements=key)
    conn.execute(statement)


def seed_catalog(conn):
    """演示领号编目：一段已登记、一段在领待登记、一段已过期释放。"""
    if conn.execute(select(func.count()).select_from(number_claims)).scalar_one():
        return
    now = utc_time()
    # 已整段登记：2001-2003，曲谱已进入借阅目录
    registered_id = conn.execute(number_claims.insert().values(
        request_key='demo-seed-registered-0001', window_start=2001, window_end=2003,
        start_no=2001, end_no=2003,
        quantity=3, status=ClaimStatus.REGISTERED, owner='operator',
        expires_at=utc_time(CLAIM_TTL_SECONDS), registered_at=now,
        created_at=utc_time(-3600))).inserted_primary_key[0]
    for number, title, copies in [
        (2001, '晨澜序曲', 2), (2002, '青崖练习曲', 0), (2003, '归舟小唱', 3)]:
        conn.execute(score_registry.insert().values(
            number=number, title=title, available_copies=copies,
            claim_id=registered_id, registrar='operator', created_at=now))
    # 在领未到期：2101-2103，等待整段登记
    conn.execute(number_claims.insert().values(
        request_key='demo-seed-held-0000000001', window_start=2001, window_end=2199,
        start_no=2101, end_no=2103,
        quantity=3, status=ClaimStatus.HELD, owner='operator',
        expires_at=utc_time(CLAIM_TTL_SECONDS), created_at=now))
    # 已过期未登记：2201-2202，号段可再发、单据不可补登
    conn.execute(number_claims.insert().values(
        request_key='demo-seed-expired-00000001', window_start=2200, window_end=2299,
        start_no=2201, end_no=2202,
        quantity=2, status=ClaimStatus.HELD, owner='operator',
        expires_at=utc_time(-60), created_at=utc_time(-CLAIM_TTL_SECONDS - 60)))
    # 领号串行化锁行；唯一约束保证幂等，运行期 _ensure_lock_row 也会兜底创建。
    if not conn.execute(select(allocation_locks.c.id)
                        .where(allocation_locks.c.name == 'number-allocation')).first():
        conn.execute(allocation_locks.insert().values(name='number-allocation'))


def seed():
    with engine.begin() as conn:
        for role in Role:
            keep_existing(conn, users, 'username', {'username': role.value, 'role': role.value,
                'password_hash': hash_password('Demo-Walkthrough-2026')})
        keep_existing(conn, cases, 'slug', {'slug': 'demo', 'title': SPEC['name'],
            'payload': SPEC['sample'], 'author': 'demo', 'created_at': utc_time()})
        seed_catalog(conn)
        return {table.name: conn.execute(select(func.count()).select_from(table)).scalar_one()
                for table in (users, cases, runs, evidence, audit,
                              number_claims, score_registry)}


if __name__ == '__main__':
    schema.create_all(engine)
    print(seed())
