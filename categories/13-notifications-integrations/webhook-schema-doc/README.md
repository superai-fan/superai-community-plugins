# JSON-Schema to Bilingual Event Payload MD / Webhook Schema 转双语事件文档生成器

`superai-webhook-schema-doc` is a pure Python 3.12 stdlib MCP plugin that flattens webhook JSON Schemas into bilingual field tables, required badges, synthesized sample payloads, and standalone Markdown or zero-CDN HTML documentation.

`superai-webhook-schema-doc` 是一个纯 Python 3.12 标准库、零外部依赖的 MCP 插件，用于将 Webhook JSON Schema 转换为双语字段字典、必填标记、示例 JSON 载荷与独立文档。

## MCP Tools / 工具列表

| Tool | Description |
| --- | --- |
| `flatten_schema_fields` | Flattens nested object/array JSON Schema properties into dot-path rows with types and required flags. |
| `synthesize_sample_payload` | Generates deterministic sample JSON payloads honoring examples, defaults, enums, and nested types. |
| `render_schema_markdown` | Renders a bilingual Markdown event doc containing the field table and JSON sample block. |
| `render_schema_html` | Renders a standalone zero-CDN HTML schema reference page with proper escaping. |

## CLI Usage / 命令行用法

```bash
python -m src.webhook_schema_doc --list-tools
python -m src.webhook_schema_doc --tool render_schema_markdown --args '{"event_name":"order.created","schema":{"type":"object","required":["id"],"properties":{"id":{"type":"string","example":"ord_1"}}}}'
```

## Zero-Trust Guarantee / 零信任声明

- 100% Python 3.12 standard library (`html`, `json`, `argparse`, `sys`, `typing`).
- Zero network calls, zero external CDNs, zero file writes.
