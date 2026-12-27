# Agent Tool Dispatch Sandbox / 智能体工具调用沙盒回放器

Pure-Python 3.12 stdlib offline harness for replaying multi-turn agent tool calls against mock fixtures and verifying call-order, argument invariants, and step/latency budgets.
纯 Python 3.12 标准库离线智能体工具调用沙盒，支持基于 Mock 夹具回放多轮调用并断言调用顺序、参数不变量与步数/延迟预算。

- Homepage: <https://superai.fan/plugins/agent-tool-sandbox>
- License: MIT

## Features / 核心功能

- **Deterministic Fixture Matching**: Matches mocked tool responses by exact `tool` + optional `match_args` subset, returning recorded outputs or simulated error payloads with zero side effects.
  **确定性夹具匹配**：按工具名与参数子集匹配 Mock 响应，零副作用重放成功或错误返回。
- **Call-Order & Sequence Assertions**: Verifies `expected_sequence`, `must_precede` ordering pairs, `forbidden_tools`, and `max_calls_per_tool` rules.
  **顺序与序列断言**：校验工具调用顺序、前置约束、禁用工具及单工具最大调用次数。
- **Argument Invariant Checks**: Evaluates declarative assertions (`equals`, `exists`, `not_contains`, `in_enum`, `min_val`, `max_val`) on captured tool arguments.
  **参数不变量校验**：对捕获的工具参数执行等值、存在性、枚举、数值范围与禁止子串检查。
- **Trace Diffing**: Compares baseline vs candidate tool traces for unexpected additions, removals, or argument drift.
  **轨迹差异对比**：比较两次回放轨迹中的工具序列与参数偏移。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `replay_sandbox` | Replay tool calls against mock fixtures and evaluate budgets and assertions. |
| `check_invariants` | Verify call-order, forbidden-tool, and argument invariants on a recorded call list. |
| `validate_fixtures` | Check mock fixture definitions for duplicates, missing fields, and conflicts. |
| `diff_traces` | Compare baseline vs candidate tool call sequences and flag regressions. |

## CLI Usage / 命令行用法

```bash
python -m src.agent_tool_sandbox --list-tools
python -m src.agent_tool_sandbox --tool replay_sandbox --args '{"calls": [{"tool": "read_doc", "args": {"id": "1"}}], "fixtures": [{"tool": "read_doc", "response": {"text": "ok"}}]}'
```

## Python API Example / Python 调用示例

```python
from src.agent_tool_sandbox import handle_tool

out = handle_tool(
    "replay_sandbox",
    {
        "calls": [{"tool": "search", "args": {"q": "cache"}}],
        "fixtures": [{"tool": "search", "match_args": {"q": "cache"}, "response": {"hits": 3}}],
        "assertions": {"expected_sequence": ["search"], "max_steps": 5},
    },
)
print(out["ok"], out["result"]["passed"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
