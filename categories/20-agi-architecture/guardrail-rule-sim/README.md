# Input/Output Policy Rule & Latency Simulator / 输入输出护栏策略规则与延迟模拟器

`superai-guardrail-rule-sim` is a pure-stdlib MCP plugin for simulating defensive allow/deny/redact/escalate guardrail pipelines, detecting shadowed/conflicting rules, and modeling latency budgets.

本插件为纯 Python 3.12 标准库实现的护栏策略规则与延迟模拟器，支持允许/拒绝/脱敏/升级短路流水线仿真、规则冲突与遮蔽审计以及 P95 延迟预算测算。

## Tools / 工具清单

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `simulate_pipeline` | Runs an ordered guardrail rule pipeline against a sample message, applying redactions, short-circuit actions, and latency totals. | 在样本消息上按序运行护栏规则流水线，执行脱敏替换、短路决策并累计延迟耗时。 |
| `audit_rules` | Checks a guardrail rule set for duplicate IDs, conflicting allow/deny actions, invalid regexes, and shadowed rules. | 审计规则集中的重复 ID、允许/拒绝冲突、无效正则与被遮蔽规则。 |
| `simulate_latency_budget` | Estimates mean/p95 guardrail overhead across a batch of test payloads against a latency ceiling. | 在批量测试载荷上估算护栏平均/P95 额外耗时并对比延迟预算上限。 |
| `reorder_for_latency` | Suggests a cost-ordered rule execution sequence placing fast high-hit deny rules ahead of expensive checks. | 建议更优的规则执行顺序，将低耗时高命中的拦截规则前置以降低整体延迟。 |

## CLI Usage / 命令行用法

```bash
python -m src.guardrail_rule_sim --list-tools
python -m src.guardrail_rule_sim --tool simulate_pipeline --args '{"text":"Hello world","rules":[{"id":"r1","action":"allow","pattern":"hello","latency_ms":2}]}'
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
