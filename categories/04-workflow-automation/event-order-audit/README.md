# Event Order & Skew Auditor (`superai-event-order-audit`)

Pure-stdlib analyzer for distributed event-stream causality inversions, partition-key skew, watermark lag, and reorder-buffer sizing.

纯标准库分布式事件流因果倒置、分区键倾斜、水位线延迟与重排缓冲容量分析工具。

## Features / 功能特性

- **Causality & Sequence Check / 因果与序列检测**: Detects per-key sequence regressions, gaps, duplicates, and cross-event timestamp inversions.
- **Partition Skew Analysis / 分区倾斜分析**: Computes Gini coefficient, hot-to-mean ratio, and top hotspot partitions across event keys.
- **Watermark Lag Modeling / 水位线延迟估算**: Tracks late-event counts and recommends allowed lateness windows for target drop tolerances.
- **Reorder Buffer Sizing / 重排缓冲计算**: Simulates out-of-order distance distributions to size bounded in-memory reorder buffers.
- **Stream Policy Audit / 流策略审计**: Scores stream ordering configurations against skew, late-drop, and key-cardinality hazards.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `detect_ordering_issues` | Find sequence gaps, duplicates, and causality inversions | 检测序列空洞、重复与因果倒置 |
| `analyze_partition_skew` | Compute Gini skew and hot-partition statistics | 计算基尼倾斜度与热点分区统计 |
| `estimate_watermark_lag` | Compute out-of-order lateness quantiles and late drops | 计算乱序延迟分位与迟到丢弃率 |
| `size_reorder_buffer` | Size a reorder buffer for target on-time ordering | 按目标有序率估算重排缓冲容量 |
| `audit_stream_ordering` | Audit event stream ordering and skew health | 审计事件流有序性与分区倾斜健康度 |

## CLI Usage / 命令行用法

```text
python -m src.event_order_audit --list-tools
python -m src.event_order_audit --tool analyze_partition_skew --args '{"events":[{"partition":0},{"partition":0},{"partition":1}]}'
```

## Python API Example / Python 调用示例

```python
from event_order_audit import handle_tool

events = [
    {"key": "ord-1", "seq": 1, "event_ts": 100, "ingest_ts": 102, "partition": 0},
    {"key": "ord-1", "seq": 3, "event_ts": 110, "ingest_ts": 112, "partition": 0},
    {"key": "ord-1", "seq": 2, "event_ts": 105, "ingest_ts": 120, "partition": 0},
]
print(handle_tool("detect_ordering_issues", {"events": events})["result"]["inversion_count"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
