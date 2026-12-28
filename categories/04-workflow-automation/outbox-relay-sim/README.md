# Outbox & CDC Relay Simulator / 事务外箱与 CDC 中继模拟器

Pure-Python 3.12 stdlib transactional outbox and CDC relay simulator with batch polling, cursor checkpoints, partition ordering checks, and lag percentiles.
纯 Python 3.12 标准库事务外箱与 CDC 中继模拟器，支持批量轮询、游标检查点、分区保序校验与消费延迟分位统计。

- Homepage: <https://superai.fan/plugins/outbox-relay-sim>
- License: MIT

## Features / 核心功能

- **Batch Polling & Checkpoints**: Simulates polling intervals, batch caps, retries, DLQ diversion, and monotonic cursor checkpoints.
  **批量轮询与检查点**：仿真轮询间隔、批次上限、失败重试、死信归集与单调游标推进。
- **Partition Ordering Verifier**: Validates strict per-partition sequence monotonicity and detects cursor gaps.
  **分区保序校验**：检测分区内序列乱序与游标空洞。
- **Batch-Size Sweep**: Evaluates candidate batch sizes to balance relay throughput against p95 lag.
  **批大小扫描调优**：对比不同批次上限对吞吐量与 P95 延迟的影响。
- **Lag Budget & Policy Audit**: Computes theoretical relay ceiling and audits checkpoint, DLQ, and polling settings.
  **延迟预算与策略审计**：测算中继理论吞吐上限并体检检查点与死信配置。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `simulate_outbox_relay` | Simulate batch polling, retries, checkpoints, and consumer lag percentiles. |
| `sweep_batch_sizes` | Sweep candidate batch sizes to find optimal lag/throughput balance. |
| `verify_partition_order` | Verify per-partition monotonic ordering and detect sequence gaps. |
| `compute_cdc_lag_budget` | Compute theoretical max relay RPS and steady-state lag estimate. |
| `audit_outbox_policy` | Audit an outbox relay config for checkpoint, DLQ, and polling risks. |

## CLI Usage / 命令行用法

```bash
python -m src.outbox_relay_sim --list-tools
python -m src.outbox_relay_sim --tool compute_cdc_lag_budget --args '{"write_rps": 80, "poll_interval_ms": 200, "batch_size": 50, "publish_ms_per_msg": 5}'
```

## Python API Example / Python 调用示例

```python
from src.outbox_relay_sim import handle_tool

events = [{"seq": i, "partition": "p0", "created_at_ms": i * 20} for i in range(1, 11)]
out = handle_tool("simulate_outbox_relay", {"events": events, "poll_interval_ms": 100, "batch_size": 5})
print(out["ok"], out["result"]["lag_p95_ms"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
