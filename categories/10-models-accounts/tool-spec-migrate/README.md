# Multi-Vendor Tool Schema Converter / 跨厂商工具规范转换器

Pure-Python 3.12 stdlib converter translating tool definitions across `mcp`, `openai_chat`, `openai_responses`, `anthropic`, and `gemini` formats while preserving constraints and reporting incompatibilities.
纯 Python 3.12 标准库跨厂商工具定义转换器，支持在 MCP、OpenAI Chat/Responses、Anthropic 与 Gemini 格式间互转并输出兼容性告警。

- Homepage: <https://superai.fan/plugins/tool-spec-migrate>
- License: MIT

## Features / 核心功能

- **Five-Format Translation**: Converts seamlessly between `mcp` (`inputSchema`), `openai_chat` (`type: "function", function: {...}`), `openai_responses` (`type: "function", parameters: {...}`), `anthropic` (`input_schema`), and `gemini` (`FunctionDeclarations` with uppercase schema types).
  **五格式互转**：覆盖 MCP、OpenAI Chat、OpenAI Responses、Anthropic 与 Gemini 函数声明结构。
- **Auto Format Detection**: Infers source format automatically from envelope field names when `source_format="auto"`.
  **源格式自动识别**：根据字段结构自动判定输入格式。
- **Loss & Constraint Warnings**: Flags constraints dropped or approximated during translation (e.g., Gemini uppercase types, `additionalProperties`, `default`, `pattern`).
  **损耗与兼容性告警**：逐项报告目标厂商可能忽略或需调整的约束关键字。
- **Round-Trip Equivalence Diff**: Verifies that converting `source -> target -> source` preserves tool names, required lists, and parameter types.
  **往返一致性校验**：验证跨厂商转换前后核心结构是否保持等价。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `convert_tools` | Convert a list of tool definitions between MCP, OpenAI Chat/Responses, Anthropic, and Gemini formats. |
| `detect_format` | Identify the vendor format of a tool definition list. |
| `check_roundtrip` | Verify structural equivalence after a `source -> target -> source` round-trip conversion. |
| `list_formats` | Return supported tool-schema formats and envelope key mappings. |

## CLI Usage / 命令行用法

```bash
python -m src.tool_spec_migrate --list-tools
python -m src.tool_spec_migrate --tool convert_tools --args '{"tools": [{"name": "ping", "description": "Check host.", "inputSchema": {"type": "object", "properties": {"host": {"type": "string"}}, "required": ["host"]}}], "target_format": "openai_chat"}'
```

## Python API Example / Python 调用示例

```python
from src.tool_spec_migrate import handle_tool

mcp_tools = [{"name": "add", "description": "Add two ints.", "inputSchema": {"type": "object", "properties": {"a": {"type": "integer"}, "b": {"type": "integer"}}, "required": ["a", "b"]}}]
out = handle_tool("convert_tools", {"tools": mcp_tools, "target_format": "anthropic"})
print(out["ok"], out["result"]["tools"][0]["input_schema"]["type"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
