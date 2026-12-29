# Saga Choreography Flow Linter (`superai-saga-choreo-lint`)

Pure-stdlib analyzer for event-driven Saga choreography graphs, detecting orphan events, cyclic trigger loops, missing compensations, and competing subscriber races.

纯标准库事件驱动 Saga 编舞图审计器，检测孤立事件、循环触发、缺失补偿动作与多订阅者竞态冲突。

## Features / 功能特性

- **Orphan & Unproduced Event Finder / 孤立事件检测**: Lists emitted events with zero consumers and subscribed events with zero producers.
- **Cyclic Trigger Detector / 循环触发检测**: Finds event-service feedback loops that can cause infinite choreography storms.
- **Compensation Coverage Check / 补偿覆盖检查**: Flags side-effecting services lacking defined compensation or rollback events.
- **Subscriber Race Auditor / 订阅者竞态检测**: Spots multiple mutating handlers competing over the same event without explicit ordering or idempotency keys.
- **Choreography vs Orchestration Advisor / 模式选型建议**: Scores coupling density and recommends choreography or centralized orchestration.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `analyze_event_graph` | Find orphan/unproduced events and trigger cycles | 检测孤立事件、无源事件与触发环路 |
| `check_compensation_gaps` | Identify mutating services missing compensations | 识别缺失补偿动作的副作用服务 |
| `detect_subscriber_races` | Detect competing mutating subscribers per event | 检测同一事件下的竞争写入订阅者 |
| `recommend_saga_style` | Recommend choreography vs orchestration | 基于复杂度推荐编舞或编排模式 |
| `audit_saga_architecture` | Full readiness scorecard for event-flow specs | 输出事件流架构综合就绪评分卡 |

## CLI Usage / 命令行用法

```text
python -m src.saga_choreo_lint --list-tools
python -m src.saga_choreo_lint --tool analyze_event_graph --args '{"services":[{"name":"orders","emits":["OrderCreated"],"listens":[]}]}'
```

## Python API Example / Python 调用示例

```python
from saga_choreo_lint import handle_tool

services = [
    {"name": "orders", "emits": ["OrderCreated"], "listens": [], "mutates_state": True, "compensates_on": "OrderCancelled"},
    {"name": "billing", "emits": ["PaymentCharged"], "listens": ["OrderCreated"], "mutates_state": True},
]
print(handle_tool("audit_saga_architecture", {"services": services})["result"]["grade"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
