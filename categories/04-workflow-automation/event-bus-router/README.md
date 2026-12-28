# Event Bus Router Simulator / 事件总线路由模拟器

Pure-Python 3.12 stdlib topic-based pub/sub event routing, payload filtering, dead-letter queue, and subscription audit simulator.
纯 Python 3.12 标准库发布/订阅事件路由、载荷过滤、死信队列与订阅冲突审计模拟器。

- Homepage: <https://superai.fan/plugins/event-bus-router>
- License: MIT

## Features / 核心功能

- **Wildcard Topic Matching**: Supports AMQP dot-separated (`*`, `#`) and MQTT slash-separated (`+`, `#`) topic patterns with segment-level diagnostics.
  **通配符主题匹配**：支持 AMQP 点分隔（`*`、`#`）与 MQTT 斜杠分隔（`+`、`#`）匹配并给出分段诊断。
- **Payload Predicate Filtering**: Filters events using nested dot-path predicates (`eq`, `neq`, `gt`, `gte`, `lt`, `lte`, `in`, `contains`, `exists`, `regex`).
  **载荷谓词过滤**：支持嵌套字段路径与 10 种比较、集合、包含、存在与正则谓词。
- **Dead-Letter Queue & Stream Simulation**: Routes unmatched or dropped events to DLQ, enforces per-subscription rate/dedupe options, and reports fan-out counts.
  **死信队列与流仿真**：将未匹配或丢弃事件导入死信队列，支持订阅级去重与数量统计。
- **Subscription Conflict Audit**: Detects duplicate subscriptions, overlapping/shadowing wildcards, overly broad catch-alls, and invalid patterns.
  **订阅冲突审计**：识别重复规则、重叠/遮蔽通配符、过宽兜底订阅及语法错误。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `match_topic` | Test concrete topics against wildcard subscription patterns. |
| `route_event` | Route one event across subscriptions with fan-out and DLQ fallback. |
| `simulate_stream` | Simulate a batch of events with dedupe, fan-out stats, and DLQ capture. |
| `audit_subscriptions` | Audit subscription definitions for conflicts, overlaps, and syntax issues. |
| `explain_route` | Produce a full per-subscription match and predicate trace for an event. |

## CLI Usage / 命令行用法

```bash
python -m src.event_bus_router --list-tools
python -m src.event_bus_router --tool match_topic --args '{"topic": "orders.us.created", "pattern": "orders.*.created", "dialect": "amqp"}'
```

## Python API Example / Python 调用示例

```python
from src.event_bus_router import handle_tool

out = handle_tool(
    "route_event",
    {
        "event": {"topic": "orders.us.paid", "payload": {"amount": 250}},
        "subscriptions": [
            {"id": "billing", "pattern": "orders.#", "target": "billing-svc", "filter": {"amount": {"gte": 100}}}
        ],
    },
)
print(out["ok"], out["result"]["targets"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
