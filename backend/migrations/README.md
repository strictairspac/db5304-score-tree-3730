# 初始结构

`src/models/tables.py` 定义关系结构。API 启动时用 `schema.create_all` 显式创建演示库中尚不存在的表；该方法只建缺失的表，不会修改已有表结构。

## 领号编目模块新增表

- `number_claims`：领号单。`request_key` 唯一用于同单重试幂等；`window_start/window_end` 记录申请的查找区间，`start_no/end_no` 记录实际领到的连续号段；`status` 为 `held/registered/expired`（`expired` 由 `expires_at` 动态判定，库里仍存 `held`）。
- `score_registry`：整段登记后的曲谱，`number` 唯一，是借阅目录的数据源，登记编号永久占用。
- `allocation_locks`：领号串行化锁行，事务内 `SELECT ... FOR UPDATE` 取行锁，保证并发领号不撞号。

需要在已有部署升级表结构时，应单独引入版本化迁移（例如 Alembic），用迁移脚本补建上述表与索引，而不是依赖 `create_all`。
