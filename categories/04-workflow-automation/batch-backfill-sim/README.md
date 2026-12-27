# Data Backfill Catch-Up Planner / 历史数据回填与限速规划器

Pure-Python 3.12 stdlib historical data-backfill planner with date/ID partition slicing, throttled catch-up ETA, checkpoint planning, cost forecasting, and live-traffic contention audits.
纯 Python 3.12 标准库历史数据回填规划器，支持日期/ID 分片、限速追平 ETA、断点续跑检查点、成本测算与在线流量保护审计。

- Homepage: <https://superai.fan/plugins/batch-backfill-sim>
- License: MIT

## Features / 核心功能

- **Date & ID Partition Slicing**: Splits large date spans or integer key ranges into deterministic balanced backfill chunks.
  **日期与 ID 分片**：将大跨度日期或主键区间切分为确定性均衡回填分区。
- **Throttled Catch-Up ETA**: Estimates runtime while verifying safe headroom against live database/API traffic limits.
  **限速追平 ETA**：计算回填总耗时并检验在线流量余量安全边界。
- **Resumable Checkpoints**: Generates periodic resume cursors and worst-case rework bounds on interruption.
  **可恢复检查点**：规划断点续跑游标并量化中断后的最大重做量。
- **Cost & Guardrail Audit**: Forecasts compute/I/O cost and flags unthrottled or oversized backfill configurations.
  **成本与护栏审计**：预估计算/读写成本并拦截无限速或分片过大风险。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `slice_partitions` | Slice a date range or integer ID range into backfill partitions. |
| `estimate_catchup_eta` | Calculate throttled catch-up ETA and live-traffic headroom safety. |
| `plan_checkpoints` | Generate resumable checkpoint milestones across partitions. |
| `estimate_backfill_cost` | Forecast compute, I/O, and retry cost for a backfill job. |
| `audit_backfill_plan` | Audit backfill config for contention, throttle, and checkpoint risks. |

## CLI Usage / 命令行用法

```bash
python -m src.batch_backfill_sim --list-tools
python -m src.batch_backfill_sim --tool slice_partitions --args '{"mode": "id", "start_id": 1, "end_id": 1000, "chunk_size": 250}'
```

## Python API Example / Python 调用示例

```python
from src.batch_backfill_sim import handle_tool

out = handle_tool("estimate_catchup_eta", {"total_rows": 500000, "throttle_rps": 200, "live_rps": 300, "db_max_rps": 1000})
print(out["ok"], out["result"]["eta_hours"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
