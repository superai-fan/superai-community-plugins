# Event-Streaming Platform Review Kit / 流式平台架构评审技能包

Offline event-streaming platform review skill built with pure Python 3.12 stdlib and zero network calls.

基于纯 Python 3.12 标准库的离线事件流式平台评审技能包，零网络调用，覆盖分区键与副本因子、消费组再均衡、保留与日志压缩、Schema 注册中心、积压告警及存储吞吐容量估算。

## Features / 核心特性
- **Partition & consumer-group auditor**: Check partition counts vs max consumers, durability settings (`RF >= 3`, `min ISR >= 2`, unclean leader election off), and cooperative rebalancing.
- **Retention & compaction check**: Validate `delete`/`compact`/`compact_delete` policies, retention windows, tombstone retention, and max message sizes.
- **Schema registry & lag audit**: Confirm registry enforcement, compatibility mode, lag alerting, and offset retention.
- **Capacity estimator**: Project total cluster storage (TB) and ingest/replication throughput (MB/s).
- **Markdown sign-off report**: Combine all sections into a clear streaming-platform review artifact.

## Tools / 工具列表
| Tool | Description |
| --- | --- |
| `audit_partition_and_groups` | Audit partition sizing, replication durability, and consumer-group rebalancing. |
| `audit_retention_compaction` | Validate cleanup policy, retention days, tombstone settings, and message caps. |
| `audit_registry_and_lag` | Audit schema registry compatibility, lag alerts, and offset retention windows. |
| `compute_stream_capacity` | Estimate replicated topic storage (TB) and aggregate throughput (MB/s). |
| `render_streaming_review` | Render a Markdown event-streaming platform review report. |

## CLI Usage / 命令行用法
```text
python -m src.streaming_arch_kit --list-tools
python -m src.streaming_arch_kit --tool compute_stream_capacity --args '{"events_per_sec":2000,"avg_event_bytes":512,"replication_factor":3,"retention_days":7}'
```

## Python API / Python 调用示例
```python
from src.streaming_arch_kit import handle_tool

res = handle_tool(
    "audit_partition_and_groups",
    {"partitions": 12, "max_consumers": 10, "replication_factor": 3, "min_insync_replicas": 2, "unclean_leader_election": False, "assignor": "cooperative_sticky"},
)
print(res["result"]["status"])
```

## License / 许可证
MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
