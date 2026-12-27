# Agent Tool Planner (`superai-agent-tool-planner`)

Pure-Python 3.12 standard-library agent tool-call planner, JSON-Schema preflight validator, and rollback trace builder.

- **Homepage**: https://superai.fan
- **Repository**: https://github.com/superai-fan
- **License**: MIT (`Copyright (c) 2026 SuperAI Open-Source Community`)

## Features (English)

- Matches goals and subtasks to registered tool JSON Schemas via lexical overlap scoring.
- Validates required arguments, field types, enums, and numeric ranges before execution.
- Estimates aggregate step cost and risk level (`low`, `medium`, `high`, `critical`) with approval flags.
- Builds reverse-order rollback plans for mutating calls and renders structured ReAct plan traces.

## 功能特点（中文）

- 基于词法匹配将目标与子任务映射到已注册工具的 JSON Schema 定义。
- 在执行前预检必填参数、类型、枚举值及数值上下限。
- 估算总调用成本与风险等级（`low` / `medium` / `high` / `critical`），并标注人工审批需求。
- 针对有副作用的调用生成逆序回滚方案与结构化 ReAct 规划轨迹。

## Tools

| Tool | Description |
| --- | --- |
| `plan_tool_calls` | Match a goal or steps to tools, validate args, estimate cost/risk, build rollback plan, and output ReAct trace. |
| `validate_tool_call` | Preflight validate a single tool invocation against its JSON Schema. |
| `build_rollback_plan` | Generate a reverse-order rollback sequence for planned mutating tool calls. |

## CLI Usage

```bash
python src/agent_tool_planner.py --list-tools
python src/agent_tool_planner.py --tool validate_tool_call --args '{"tool": "read_doc", "arguments": {"id": "1"}, "schema": {"type": "object", "required": ["id"], "properties": {"id": {"type": "string"}}}}'
```
