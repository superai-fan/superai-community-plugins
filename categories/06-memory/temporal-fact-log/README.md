# Temporal Fact Log / 双时态事实账本

Pure-Python 3.12 stdlib bitemporal fact ledger for point-in-time queries, interval validation, and snapshot diffing.
纯 Python 3.12 标准库离线双时态事实账本插件，支持时间点回溯、区间完整性检查与快照对比。

- Homepage: <https://superai.fan/plugins/temporal-fact-log>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Bitemporal Records**: Tracks both valid time (`valid_from`, `valid_to`) and transaction/record time (`recorded_at`) for every fact triple.
  **双时态建模**：同时记录每条事实的业务有效期区间与系统录入时间。
- **Point-in-Time Queries**: Evaluates `as_of` snapshots across valid time and optional `recorded_as_of` cutoffs to reconstruct historical belief states.
  **时间点查询**：支持按业务时间与记录时间双维度重建任意时刻的知识快照。
- **Overlap & Gap Detection**: Identifies overlapping conflicting intervals and coverage gaps per `(subject, predicate)` slot.
  **重叠与断档检测**：自动发现同一主谓槽位下的时间重叠冲突与覆盖空白区间。
- **Snapshot Diffs & Timelines**: Compares two dates (`from_date`, `to_date`) into added, removed, and changed facts, and renders ordered slot timelines.
  **快照对比与时间线**：比较两个时间点的知识差异并输出有序演变轨迹。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `validate_ledger` | Validate temporal intervals (`valid_from < valid_to`) and normalize bitemporal entries. |
| `query_as_of` | Query active facts at `valid_as_of` (and optional `recorded_as_of`) with filters. |
| `detect_anomalies` | Detect overlapping intervals and gaps per `(subject, predicate)` timeline. |
| `diff_snapshots` | Compare active knowledge snapshots between two points in time. |
| `slot_timeline` | Return the chronological revision timeline for one `(subject, predicate)` slot. |

## CLI Usage / 命令行用法

```bash
python -m src.temporal_fact_log --list-tools
python -m src.temporal_fact_log --tool query_as_of --args '{"entries": [{"subject": "Alice", "predicate": "city", "value": "Tokyo", "valid_from": "2026-01-01", "valid_to": "2026-06-30", "recorded_at": "2026-01-02"}], "valid_as_of": "2026-03-01"}'
```

## Python API Example / Python 调用示例

```python
from src.temporal_fact_log import handle_tool

entries = [
    {"id": "e1", "subject": "App", "predicate": "tier", "value": "starter", "valid_from": "2026-01-01", "valid_to": "2026-06-01", "recorded_at": "2026-01-01"},
    {"id": "e2", "subject": "App", "predicate": "tier", "value": "pro", "valid_from": "2026-06-01", "recorded_at": "2026-06-01"},
]
out = handle_tool("diff_snapshots", {"entries": entries, "from_date": "2026-03-01", "to_date": "2026-09-01"})
print(out["ok"], out["result"]["changed_count"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
