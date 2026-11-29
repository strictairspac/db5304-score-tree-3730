from enum import StrEnum


class Role(StrEnum):
    OPERATOR = 'operator'
    REVIEWER = 'reviewer'
    VIEWER = 'viewer'


class Status(StrEnum):
    QUEUED = 'queued'
    RUNNING = 'running'
    COMPLETE = 'complete'
    FAILED = 'failed'


class ClaimStatus(StrEnum):
    # 已领取、登记截止时间未到，号段处于占用状态
    HELD = 'held'
    # 整段已登记，曲谱进入借阅目录
    REGISTERED = 'registered'
    # 截止时间已过且未整段登记，号段可再次发放；该单不能补登
    EXPIRED = 'expired'


# 领号编号取值范围（与曲谱编号口径一致）
MIN_NUMBER = 1
MAX_NUMBER = 999_999_999
# 一次领号个数上限
MAX_QUANTITY = 10_000
# 领号登记期限（秒）：到期未整段登记即释放
CLAIM_TTL_SECONDS = 7 * 24 * 3600
# 单号段登记条目上限
MAX_REGISTRY_ROWS = 10_000
