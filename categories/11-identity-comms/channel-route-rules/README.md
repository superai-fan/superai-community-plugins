# Channel Routing Rule Engine / 全渠道通知路由规则引擎

Pure-Python 3.12 stdlib omnichannel notification routing, throttling, dedupe simulation, dead-rule auditing, and rule-set diff engine.
纯 Python 3.12 标准库全渠道通知路由、限流去重仿真、死规则检测与规则集差异对比工具。

- Homepage: <https://superai.fan/plugins/channel-route-rules>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Priority Routing & Fan-Out**: Evaluates event attributes against priority-ordered predicates (`eq`, `in`, `prefix`, `contains`, glob wildcards) with `stop_on_match` or multi-channel fan-out.
  **优先级路由与扇出**：支持多种条件匹配与终止/扇出模式，解析目标通知通道及升级策略。
- **Delivery Trace Simulation**: Replays event bursts enforcing per-rule dedupe windows, quiet-hours deferral, and per-channel throttle caps.
  **投递链路仿真**：模拟事件流并执行去重窗口、免打扰延迟与通道限流判定。
- **Dead-Rule & Shadow Audit**: Identifies rules shadowed by broader higher-priority `stop_on_match` rules, duplicate rules, and empty channel targets.
  **死规则与遮蔽审计**：识别永远无法命中的被遮蔽规则、重复规则与空目标通道。
- **Rule Diff & Channel Coverage Matrix**: Compares rule revisions and summarizes which severities map to which channels.
  **规则差异与覆盖矩阵**：对比规则版本变化并生成级别到通道的路由覆盖汇总。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `evaluate_routing` | Match an event against prioritized omnichannel routing rules. |
| `simulate_delivery_trace` | Simulate delivery with dedupe windows, quiet hours, and throttling caps. |
| `audit_dead_rules` | Detect shadowed/unreachable rules, duplicates, and misconfigurations. |
| `diff_routing_rules` | Compare two routing rule sets for added, removed, and changed rules. |
| `explain_channel_matrix` | Build a summary matrix of channels, severities, and throttling coverage. |

## CLI Usage / 命令行用法

```bash
python -m src.channel_route_rules --list-tools
python -m src.channel_route_rules --tool evaluate_routing --args '{"event": {"severity": "critical", "service": "api"}, "rules": [{"id": "r1", "priority": 1, "match": {"severity": "critical"}, "channels": ["pager", "chat"]}]}'
```

## Python API Example / Python 调用示例

```python
from src.channel_route_rules import handle_tool

out = handle_tool(
    "evaluate_routing",
    {
        "event": {"severity": "critical", "service": "billing"},
        "rules": [{"id": "r1", "priority": 1, "match": {"severity": "critical"}, "channels": ["pager"]}],
    },
)
print(out["ok"], out["result"]["channels"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
