# MCP Tool Description Ambiguity Linter (`superai-agent-tool-audit`)

**English** | Pure Python 3.12 stdlib MCP plugin that lints MCP tool definitions for vague descriptions, missing parameter types/descriptions/enums, overlapping verbs or names across a catalog, and excessive JSON Schema nesting depth.

**中文** | 纯 Python 3.12 标准库 MCP 插件，用于审计 MCP 工具定义的模糊描述、缺失参数类型/说明/枚举约束、工具目录内的命名/动词冲突以及过深的 Schema 嵌套层级。

## Tools / 工具列表

| Tool | Description (EN / ZH) |
| --- | --- |
| `audit_tool_spec` | Score a single MCP tool spec for clarity and schema rigor / 为单个 MCP 工具的清晰度与约束完备性打分 |
| `audit_tool_catalog` | Lint a full MCP tool catalog including cross-tool overlaps / 审计整套工具目录并检测跨工具歧义重叠 |
| `check_param_depth` | Measure schema nesting depth and wide object complexity / 检测参数 Schema 嵌套深度与过宽对象 |
| `suggest_description_fixes` | Emit actionable rewrite suggestions for flagged tool specs / 为问题工具输出可执行的描述修订建议 |

## CLI Usage / 命令行用法

```bash
python -m src.agent_tool_audit --list-tools
python -m src.agent_tool_audit --tool audit_tool_spec --args '{"tool":{"name":"do_thing","description":"Does stuff","inputSchema":{"type":"object","properties":{"x":{}}}}}'
```
