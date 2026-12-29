# Tool Call JSON Repair / 工具调用 JSON 修复器

Pure-Python 3.12 stdlib engine for repairing malformed LLM JSON outputs and tool-call arguments with JSON Schema coercion and detailed repair logs.
纯 Python 3.12 标准库离线引擎，用于修复大模型生成的异常 JSON 与工具调用参数，支持按 JSON Schema 进行类型强转、参数校验及修复日志输出。

- Homepage: <https://superai.fan/plugins/tool-call-repair>
- License: MIT

## Features / 核心功能

- **Fence & Prose Extraction**: Strips markdown code fences and extracts embedded JSON payloads from conversational wrappers.
  **围栏与文本剥离**：自动移除 Markdown 代码块围栏并从混合文本中提取 JSON 主体。
- **Deterministic Syntax Repair**: Removes JS-style comments, fixes single quotes, unquoted keys, Python literals (`True`/`False`/`None`), trailing commas, unescaped control chars, and unbalanced braces or brackets.
  **确定性语法修复**：支持去除注释、单引号转双引号、补全键名引号、转换 Python 字面量、移除尾随逗号、转义字符串内换行及补全未闭合括号。
- **Schema Coercion & Validation**: Coerces stringified numbers, booleans, and nested JSON values against target JSON Schema rules and emits path-level errors.
  **Schema 类型强转与校验**：按目标 JSON Schema 自动转换字符串化的数值/布尔/嵌套对象，并生成路径级校验报告。
- **Explainable Repair Logs**: Records every transformation step and summarizes before/after differences for auditability.
  **可解释修复日志**：记录每一步修复动作与前后差异摘要，便于调试与审计。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `repair_json` | Repair malformed JSON text and emit parsed output plus repair log. |
| `repair_tool_call` | Repair a tool-call payload with optional schema coercion and validation. |
| `coerce_to_schema` | Coerce parsed values toward a JSON Schema subset and report changes. |
| `validate_tool_args` | Validate argument objects against a JSON Schema subset without mutating. |
| `batch_repair_calls` | Repair multiple tool calls in one batch with aggregate statistics. |

## CLI Usage / 命令行用法

```bash
python -m src.tool_call_repair --list-tools
python -m src.tool_call_repair --tool repair_json --args '{"raw": "```json\n{count: \"42\", ok: True,}\n```"}'
```

## Python API Example / Python 调用示例

```python
from src.tool_call_repair import handle_tool

out = handle_tool(
    "repair_tool_call",
    {
        "name": "search_docs",
        "arguments": "```json\n{'limit': '10', 'exact': 'true',}\n```",
        "schema": {
            "type": "object",
            "properties": {
                "limit": {"type": "integer", "minimum": 1},
                "exact": {"type": "boolean"},
            },
            "required": ["limit"],
        },
    },
)
print(out["ok"], out["result"]["repaired_arguments"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
