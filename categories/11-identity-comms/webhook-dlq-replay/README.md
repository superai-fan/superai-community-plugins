# Webhook DLQ Replay Planner / Webhook 死信分桶与重放规划器

Offline webhook dead-letter queue bucketizer and selective-replay planner built with pure Python 3.12 stdlib (zero network calls).

纯 Python 3.12 标准库实现的离线 Webhook 死信分桶与选择性重放规划工具，零网络调用。

## Features / 核心特性

- **Multi-dimensional bucketing / 多维故障分桶**: Groups failed webhook events by HTTP status class/code, endpoint, and configurable time window.
- **Selective eligibility filtering / 选择性过滤**: Separates replayable transient errors (`429`, `5xx`, timeouts) from stale, permanent `4xx`, or already-superseded events.
- **Causal-key batch planning / 因果保序分批**: Preserves per-entity sequence order while packing events into throttled replay batches.
- **Impact & duration estimation / 冲击与耗时评估**: Computes expected replay waves, peak rate, total wall time, and retry headroom.
- **Markdown plan export / 重放计划导出**: Summarizes buckets, skipped counts, and ordered batch plans in Markdown.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `bucket_dlq_events` | Aggregate DLQ events by HTTP status, endpoint, and time window. | 按 HTTP 状态码、端点与时间窗聚合死信事件。 |
| `filter_replay_candidates` | Filter stale, permanent-failure, and superseded DLQ events. | 过滤过期、永久失败及已被替代的死信事件。 |
| `plan_causal_replay_batches` | Group replayable events into causal-ordered, throttled batches. | 生成保持因果键顺序且限流的分组重放批次。 |
| `estimate_replay_impact` | Estimate batch waves, wall time, and endpoint burst rate. | 估算重放波次、总耗时与目标端点峰值速率。 |
| `render_replay_plan_markdown` | Render a concise Markdown DLQ bucket and replay plan report. | 输出简洁的 Markdown 死信分桶与重放计划。 |

## CLI Usage / 命令行用法

```text
python src/webhook_dlq_replay.py --list-tools
python src/webhook_dlq_replay.py --tool bucket_dlq_events --args '{"events":[{"id":"E1","endpoint":"hook-a","status":503,"timestamp":100}]}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

res = handle_tool(
    "bucket_dlq_events",
    {"events": [{"id": "E1", "endpoint": "hook-a", "status": 503, "timestamp": 100}]},
)
print(res["ok"], res["result"]["bucket_count"])
```

## License / 开源协议

MIT License - Copyright (c) 2026 SuperAI Open-Source Community.
