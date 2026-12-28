# offline-queue-sim

**Mobile Offline-First Sync Queue Simulator / 移动端离线队列与冲突合并模拟器**

Pure Python 3.12 stdlib plugin that simulates mobile offline-first mutation queues: deduplicates and coalesces queued operations by idempotency key or entity field, projects optimistic client state, compares vector clocks and merges conflicts (`lww`, `server_wins`, `client_wins`, `manual_review`), and models exponential-backoff reconnect queue draining.

纯 Python 3.12 标准库插件：模拟移动端离线优先写操作队列，支持按幂等键或实体字段去重合并、乐观状态投影、向量时钟偏序判定与冲突合并策略（`lww` / `server_wins` / `client_wins` / `manual_review`），以及指数退避重连排空模拟。

## Tools / 工具清单

| Tool | Description (EN / ZH) |
| --- | --- |
| `compact_mutation_queue` | Deduplicate by idempotency key and coalesce redundant entity updates/deletes to shrink replay payload. / 按幂等键去重并合并同实体冗余更新/删除以压缩回放载荷。 |
| `compare_vector_clocks` | Compare two vector clocks returning `equal`, `before`, `after`, or `concurrent` plus merged clock. / 对比两个向量时钟并返回 `equal`、`before`、`after` 或 `concurrent` 关系及合并时钟。 |
| `merge_entity_states` | Reconcile local and remote entity records using vector clocks and LWW/server/client/manual policies. / 基于向量时钟与 LWW/服务端优先/客户端优先/人工复核策略合并双端记录。 |
| `simulate_reconnect_drain` | Simulate draining a queued batch over flaky mobile reconnects with exponential backoff and DLQ routing. / 模拟弱网重连场景下带指数退避与死信路由的队列排空过程。 |

## CLI Usage / 命令行用法

```bash
python -m src.offline_queue_sim --list-tools

python -m src.offline_queue_sim --tool compare_vector_clocks --args '{"clock_a":{"mobile":2,"server":1},"clock_b":{"mobile":1,"server":2}}'
```

## Testing / 测试

```bash
python -m pytest -q
```
