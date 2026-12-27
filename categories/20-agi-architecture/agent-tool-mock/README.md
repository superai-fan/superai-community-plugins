# Deterministic Offline MCP Tool Mock Server / 确定性离线 MCP 工具仿真桩引擎

`superai-agent-tool-mock` is a pure-stdlib MCP plugin for defining declarative tool fixtures, simulating call sequences with fault/latency injection, verifying call assertions, and auditing fixture coverage.

本插件为纯 Python 3.12 标准库实现的离线 MCP 工具仿真桩引擎，支持参数匹配规则、按序/故障注入响应、状态计数器、调用断言核验与夹具覆盖率审计。

## Tools / 工具清单

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `simulate_calls` | Executes an ordered list of `{tool, args}` calls against declarative fixtures with match rules, sequences, latency, and fault injection. | 依据声明式夹具按序执行工具调用列表，支持参数匹配、序列响应、时延模拟与故障注入。 |
| `validate_fixtures` | Audits fixture definitions for missing tool names, duplicate IDs, malformed match clauses, and unreachable fallback rules. | 审计夹具定义中的缺失工具名、重复 ID、无效匹配规则与不可达兜底条目。 |
| `assert_expectations` | Checks a simulation trace against expected call counts, argument constraints, and error counts. | 对仿真轨迹执行调用次数、参数约束与错误次数断言校验。 |
| `coverage_report` | Reports which fixture rules were exercised, hit counts, and dead/unused fixture entries. | 报告各夹具规则命中次数与未覆盖的冗余夹具。 |

## CLI Usage / 命令行用法

```bash
python -m src.agent_tool_mock --list-tools
python -m src.agent_tool_mock --tool simulate_calls --args '{"fixtures":[{"id":"f1","tool":"ping","response":{"ok":true}}],"calls":[{"tool":"ping","args":{}}]}'
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
