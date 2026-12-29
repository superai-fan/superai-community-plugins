# State Machine Flow (`state-machine-flow`)

[SuperAI Plugin Directory](https://superai.fan) · [GitHub](https://github.com/superai-fan)

## Overview / 简介

**EN:** Pure Python 3.12 standard-library declarative finite-state machine (FSM) compiler and runner featuring unreachable-state checks, safe declarative guard expressions, transition audit logs, and Mermaid `stateDiagram-v2` export.

**中文：** 纯 Python 3.12 标准库声明式有限状态机（FSM）编译器与执行器，提供不可达状态分析、安全守卫条件求值、完整流转审计日志与 Mermaid 状态图导出。

## Features / 核心特性

- FSM validation identifying invalid references, unreachable states, and terminal states
- Safe guard expressions (`eq`, `ne`, `gt`, `gte`, `lt`, `lte`, `in`, `exists`, `and`, `or`, `not`)
- Context mutation actions (`set`, `inc`) executed on accepted transitions
- Full audit log capturing accepted and rejected events
- Mermaid `stateDiagram-v2` export
- 零代码执行的安全守卫表达式与状态可达性分析

## MCP / SuperAI Tools

| Tool | Description |
|------|-------------|
| `compile_fsm` | Validate a declarative FSM specification and report reachability and terminal states. |
| `run_fsm` | Run a sequence of events against an FSM and emit final state, context, and audit log. |
| `export_mermaid` | Export an FSM specification as a Mermaid `stateDiagram-v2` diagram. |

## CLI Usage / 命令行使用

```bash
python src/state_machine_flow.py --list-tools
python src/state_machine_flow.py --tool compile_fsm --args '{"spec": {"initial": "idle", "states": ["idle", "done"], "transitions": [{"from": "idle", "event": "go", "to": "done"}]}}'
```

## Python API Example

```python
from state_machine_flow import handle_tool

spec = {"initial": "draft", "states": ["draft", "published"], "transitions": [{"from": "draft", "event": "publish", "to": "published"}]}
print(handle_tool("export_mermaid", {"spec": spec}))
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
