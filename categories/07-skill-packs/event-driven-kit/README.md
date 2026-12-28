# Event-Driven Architecture Review Kit / 事件驱动架构评审技能包

Offline event-driven architecture review skill built with pure Python 3.12 stdlib and zero network calls.

基于纯 Python 3.12 标准库的离线事件驱动架构评审技能包，零网络调用，覆盖事件 Schema 演进、消费者幂等性、DLQ 设计、顺序与背压控制、发件箱模式与积压就绪度评估。

## Features / 核心特性
- **Schema evolution audit**: Verify envelope keys, compatibility mode (`backward`, `forward`, `full`), semantic version tags, and max payload sizes.
- **Consumer resilience audit**: Validate idempotency, dedup keys, finite retries, exponential backoff, DLQ destination, owner, and alerts.
- **Ordering & backpressure check**: Inspect partition keys, prefetch bounds, concurrency caps, backpressure mode, and lag SLO headroom.
- **Outbox & replay readiness**: Check transactional outbox usage, retention vs replay window, and side-effect isolation during replays.
- **Markdown sign-off report**: Combine all sections into a clear release-gate report.

## Tools / 工具列表
| Tool | Description |
| --- | --- |
| `audit_event_schemas` | Audit event envelope fields, schema compatibility modes, and payload size caps. |
| `audit_consumer_resilience` | Verify idempotency, DLQ setup, owners, retry caps, and backoff policies. |
| `evaluate_ordering_backpressure` | Evaluate ordering keys, concurrency/prefetch limits, backpressure, and lag thresholds. |
| `check_outbox_and_replay` | Check transactional outbox publishing, retention windows, and replay safety. |
| `render_eda_review` | Render a Markdown event-driven architecture review report. |

## CLI Usage / 命令行用法
```text
python -m src.event_driven_kit --list-tools
python -m src.event_driven_kit --tool audit_consumer_resilience --args '{"consumers":[{"name":"email-worker","idempotent":true,"dlq_configured":true,"dlq_owner":"comms","max_retries":3,"exponential_backoff":true}]}'
```

## Python API / Python 调用示例
```python
from src.event_driven_kit import handle_tool

res = handle_tool(
    "audit_event_schemas",
    {"events": [{"name": "order.created", "envelope_fields": ["event_id", "event_type", "schema_version", "occurred_at", "source"], "compatibility": "backward", "max_payload_kb": 16}]},
)
print(res["result"]["status"])
```

## License / 许可证
MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
