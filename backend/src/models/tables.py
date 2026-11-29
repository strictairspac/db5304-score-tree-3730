from sqlalchemy import (JSON, BigInteger, Column, ForeignKey, Index, Integer,
                        MetaData, String, Table, Text)

schema = MetaData()
users = Table('accounts', schema,
    Column('id', Integer, primary_key=True),
    Column('username', String(40), nullable=False, unique=True),
    Column('password_hash', String(200), nullable=False),
    Column('role', String(20), nullable=False))
cases = Table('business_cases', schema,
    Column('id', Integer, primary_key=True),
    Column('slug', String(64), nullable=False, unique=True),
    Column('title', String(120), nullable=False),
    Column('payload', JSON, nullable=False),
    Column('author', String(40), nullable=False),
    Column('created_at', String(32), nullable=False))
runs = Table('business_runs', schema,
    Column('id', Integer, primary_key=True),
    Column('case_id', ForeignKey('business_cases.id'), nullable=False, index=True),
    Column('status', String(20), nullable=False, index=True),
    Column('owner', String(40), nullable=False),
    Column('attempt_token', String(36)),
    Column('started_at', String(32)),
    Column('finished_at', String(32)),
    Column('created_at', String(32), nullable=False),
    Column('error', Text))
evidence = Table('business_evidence', schema,
    Column('id', Integer, primary_key=True),
    Column('run_id', ForeignKey('business_runs.id'), nullable=False, unique=True),
    Column('report', JSON, nullable=False),
    Column('digest', String(64), nullable=False),
    Column('reviewer', String(40)),
    Column('review_note', String(500)),
    Column('reviewed_at', String(32)))
audit = Table('audit_events', schema,
    Column('id', Integer, primary_key=True),
    Column('actor', String(40), nullable=False),
    Column('action', String(32), nullable=False),
    Column('reference', String(50), nullable=False),
    Column('created_at', String(32), nullable=False))

# ---------------------------------------------------------------------------
# 领号编目：领号单（一次领取一段连续编号）
# ---------------------------------------------------------------------------
number_claims = Table('number_claims', schema,
    Column('id', Integer, primary_key=True),
    Column('request_key', String(36), nullable=False, unique=True),
    Column('window_start', BigInteger, nullable=False),
    Column('window_end', BigInteger, nullable=False),
    Column('start_no', BigInteger, nullable=False),
    Column('end_no', BigInteger, nullable=False),
    Column('quantity', Integer, nullable=False),
    Column('status', String(16), nullable=False, index=True),
    Column('owner', String(40), nullable=False),
    Column('expires_at', String(32), nullable=False),
    Column('registered_at', String(32)),
    Column('created_at', String(32), nullable=False),
    Index('ix_number_claims_range', 'start_no', 'end_no'))

# ---------------------------------------------------------------------------
# 领号编目：已登记曲谱（整段登记后进入借阅目录）
# ---------------------------------------------------------------------------
score_registry = Table('score_registry', schema,
    Column('id', Integer, primary_key=True),
    Column('number', BigInteger, nullable=False, unique=True),
    Column('title', String(120), nullable=False),
    Column('available_copies', Integer, nullable=False),
    Column('claim_id', ForeignKey('number_claims.id'), nullable=False),
    Column('registrar', String(40), nullable=False),
    Column('created_at', String(32), nullable=False),
    Index('ix_score_registry_range', 'number'))

# ---------------------------------------------------------------------------
# 领号编目：单例行锁，串行化领号事务，保证并发不撞号
# ---------------------------------------------------------------------------
allocation_locks = Table('allocation_locks', schema,
    Column('id', Integer, primary_key=True),
    Column('name', String(40), nullable=False, unique=True))
