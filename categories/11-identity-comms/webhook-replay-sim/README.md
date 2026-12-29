# Webhook Replay Simulator / Webhook 重放与积压模拟器

Pure-Python 3.12 stdlib simulator for webhook outage catch-up, dead-letter queue (DLQ) replay, partition ordering, idempotency deduplication, and exponential retry scheduling.
纯 Python 3.12 标准库 Webhook 故障积压回放、死信重放、分区保序、幂等去重与指数退避调度模拟器。

- Homepage: <https://superai.fan/plugins/webhook-replay-sim>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Outage Catch-Up Math**: Computes net drain rate, recovery time, unbounded-growth warnings, and SLA breach verdicts for arbitrary backlog bursts.
  **积压排空估算**：计算净消费速率、恢复耗时、队列发散告警与 SLA 达标判定。
- **Partitioned Replay Simulation**: Enforces idempotency deduplication, per-partition FIFO head-of-line ordering, rate limits, and retry caps while tracing delivered, deduped, blocked, and DLQ events.
  **分区保序回放仿真**：模拟幂等去重、队头阻塞、限速与重试上限，输出逐条投递轨迹。
- **Exponential Backoff Planner**: Produces capped exponential retry schedules with per-attempt and cumulative wait offsets.
  **指数退避计划**：生成带上限封顶的重试间隔与累计等待时间表。
- **Sequence & Strategy Comparison**: Audits replayed streams for sequence gaps/duplicates and recommends the minimum drain rate meeting SLA.
  **乱序检测与策略对比**：发现分区序号空洞/重复并推荐满足 SLA 的最小回放速率。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `estimate_catchup_time` | Estimate backlog recovery time and SLA compliance for drain/incoming rates. |
| `simulate_replay_queue` | Replay events with dedupe, partition ordering, rate caps, and retry backoff. |
| `plan_backoff_schedule` | Generate a capped exponential retry backoff schedule. |
| `detect_out_of_order` | Detect sequence gaps, duplicates, and out-of-order events per partition. |
| `compare_replay_strategies` | Compare candidate drain rates against a target recovery SLA. |

## CLI Usage / 命令行用法

```bash
python -m src.webhook_replay_sim --list-tools
python -m src.webhook_replay_sim --tool estimate_catchup_time --args '{"backlog_size": 1200, "rate_per_second": 10, "incoming_per_second": 2, "sla_seconds": 300}'
```

## Python API Example / Python 调用示例

```python
from src.webhook_replay_sim import handle_tool

out = handle_tool("estimate_catchup_time", {"backlog_size": 1200, "rate_per_second": 10, "incoming_per_second": 2})
print(out["ok"], out["result"]["recovery_seconds"], out["result"]["sla_met"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
