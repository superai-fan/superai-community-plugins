# Webhook Event Catalog & Sample Doc Gen / Webhook 事件目录与订阅文档生成器

`superai-webhook-event-cat` is a pure Python 3.12 stdlib MCP plugin that compiles declarative webhook event registries into bilingual Markdown and standalone zero-CDN HTML subscription documentation with payload samples, retry headers, and lifecycle tags.

`superai-webhook-event-cat` 是一个纯 Python 3.12 标准库、零外部依赖的 MCP 插件，用于校验并将 Webhook 事件注册表编译为双语 Markdown 和零 CDN 的 HTML 订阅文档。

## MCP Tools / 工具列表

| Tool | Description |
| --- | --- |
| `validate_event_registry` | Validates event names, duplicate entries, lifecycle status, version tags, and sample payloads. |
| `render_catalog_markdown` | Generates grouped bilingual Markdown docs with retry headers and formatted JSON payload samples. |
| `render_catalog_html` | Builds a self-contained zero-CDN HTML event catalog with client-side search filter. |
| `diff_event_catalogs` | Compares two event registry versions to report added, deprecated, removed, and changed events. |

## CLI Usage / 命令行用法

```bash
python -m src.webhook_event_cat --list-tools
python -m src.webhook_event_cat --tool validate_event_registry --args '{"events":[{"name":"order.paid","category":"billing","version":"v1","summary_en":"Order settled","summary_zh":"订单支付完成","sample_payload":{"id":"ord_1","amount":1200}}]}'
```

## Zero-Trust Guarantee / 零信任声明

- 100% Python 3.12 standard library (`html`, `json`, `argparse`, `re`, `sys`, `typing`).
- Zero network calls, zero external CDNs, zero file writes.
- RFC 2606 links only (`https://hooks.example.org`).
