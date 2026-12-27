# MCP Schema Bridge / MCP 工具契约桥接器

Pure-Python 3.12 stdlib bidirectional converter, validator, breaking-change differ, and sample payload generator for MCP, OpenAI, Anthropic, and DSH tool schemas.
纯 Python 3.12 标准库离线工具契约桥接插件，支持 MCP、OpenAI、Anthropic 与 DSH 工具规范之间的双向转换、校验、差异检测与示例载荷生成。

- Homepage: <https://superai.fan/plugins/mcp-schema-bridge>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Bidirectional Conversion**: Convert single or batched tool descriptors across `mcp`, `openai`, `anthropic`, and `dsh` schemas while preserving constraints and descriptions.
  **双向格式转换**：支持单条与批量工具描述符在 `mcp`、`openai`、`anthropic`、`dsh` 四种格式间无损转换。
- **JSON Schema Validation**: Recursively validate schema structure (`type`, `required`, `enum`, nested `object`/`array`, bounds, combinators) and optional instance payloads.
  **JSON Schema 校验**：递归校验契约结构及可选示例载荷的类型、必填项、枚举值、嵌套结构与边界约束。
- **Breaking-Change Diff**: Compare old and new tool schemas and classify changes as breaking or non-breaking with severity levels.
  **破坏性变更比对**：对比新旧工具契约并分级标注破坏性与非破坏性变更。
- **Sample Payload Synthesis**: Generate minimal valid JSON payloads covering required properties, enums, nested objects/arrays, and bounds.
  **最小示例生成**：根据契约自动合成最小合规 JSON 示例载荷。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `convert_tool_schema` | Convert one tool spec between `mcp`, `openai`, `anthropic`, and `dsh`. |
| `convert_batch_schemas` | Batch-convert multiple tool specs with per-item error isolation. |
| `validate_json_schema` | Validate a JSON Schema definition and an optional sample payload. |
| `diff_tool_schemas` | Diff old vs new tool schemas for breaking and non-breaking changes. |
| `generate_sample_payload` | Synthesize a minimal valid payload matching a JSON Schema. |

## CLI Usage / 命令行用法

```bash
python -m src.mcp_schema_bridge --list-tools
python -m src.mcp_schema_bridge --tool generate_sample_payload --args '{"schema": {"type": "object", "required": ["city"], "properties": {"city": {"type": "string"}}}}'
```

## Python API Example / Python 调用示例

```python
from src.mcp_schema_bridge import handle_tool

mcp_tool = {
    "name": "lookup_doc",
    "description": "Find a document by id.",
    "inputSchema": {
        "type": "object",
        "properties": {"doc_id": {"type": "string"}},
        "required": ["doc_id"],
    },
}
out = handle_tool("convert_tool_schema", {"tool": mcp_tool, "source_format": "mcp", "target_format": "openai"})
print(out["ok"], out["result"]["converted"]["function"]["name"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
