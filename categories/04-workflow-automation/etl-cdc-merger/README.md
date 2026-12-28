# CDC Snapshot & Binlog Merger (`superai-etl-cdc-merger`)

Pure-stdlib Change Data Capture (CDC) snapshot and binlog upsert/delete merge simulator with LSN ordering, tombstone retention, and schema-drift detection.

纯标准库 CDC 快照与增量日志合并仿真器，提供 LSN 顺序合并、墓碑删除、乱序回放检测与模式漂移告警。

## Features / 功能特性

- **Snapshot + Binlog Merge / 快照增量合并**: Reconciles base snapshot rows with LSN-tagged `insert`, `update`, and `delete` events deterministically.
- **Out-of-Order & Duplicate Guard / 乱序与重复防护**: Flags stale LSN replays, duplicate LSN events, and updates referencing deleted tombstones.
- **Log Compaction / 日志压缩**: Collapses redundant mutations per primary key down to the latest surviving state while respecting tombstone retention cutoffs.
- **Schema-Drift Detection / 模式漂移检测**: Spots newly added columns, removed fields, and value-type shifts between snapshot and CDC payloads.
- **Pipeline Audit / 流水线审计**: Evaluates CDC configs for missing LSN watermarks, zero tombstone TTL, and unsafe blind overwrites.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `merge_cdc_stream` | Merge snapshot rows with LSN-ordered CDC events | 合并基线快照与按 LSN 排序的 CDC 事件 |
| `compact_change_log` | Compact CDC change log per key with retention | 按主键压缩变更日志并尊重墓碑保留期 |
| `detect_schema_drift` | Detect added, dropped, or type-shifted fields | 检测新增、缺失或类型变化的字段 |
| `verify_lsn_continuity` | Audit event LSNs for gaps, duplicates, regressions | 审计事件 LSN 的连续性、重复与回退 |
| `audit_cdc_pipeline` | Score CDC pipeline configuration readiness | 评估 CDC 流水线配置就绪度 |

## CLI Usage / 命令行用法

```text
python -m src.etl_cdc_merger --list-tools
python -m src.etl_cdc_merger --tool verify_lsn_continuity --args '{"events":[{"lsn":10},{"lsn":12}]}'
```

## Python API Example / Python 调用示例

```python
from etl_cdc_merger import handle_tool

snapshot = [{"id": 1, "name": "alpha", "price": 10}]
events = [
    {"op": "update", "lsn": 5, "key": 1, "after": {"id": 1, "name": "alpha", "price": 12}},
    {"op": "insert", "lsn": 6, "key": 2, "after": {"id": 2, "name": "beta", "price": 20}},
]
print(handle_tool("merge_cdc_stream", {"snapshot": snapshot, "events": events, "key_field": "id"})["result"]["rows"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
