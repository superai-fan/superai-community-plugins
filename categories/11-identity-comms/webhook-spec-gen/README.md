# Webhook Spec Generator / Webhook 事件规范生成器

Offline webhook event-catalog and AsyncAPI-lite specification builder built with pure Python 3.12 stdlib (zero network calls).

纯 Python 3.12 标准库实现的离线 Webhook 事件目录与轻量 AsyncAPI 规范生成校验工具，零网络调用。

## Features / 核心特性

- **AsyncAPI-lite spec builder / 轻量规范构建**: Compiles structured event definitions, delivery headers, and retry policies into a canonical spec object.
- **Contract validation / 契约校验**: Flags invalid event naming, missing required schema fields, weak retry limits, and missing delivery headers.
- **Deterministic sample payloads / 示例载荷生成**: Synthesizes realistic mock event envelopes and data bodies directly from schema types.
- **Version diffing / 版本差异对比**: Detects added, removed, and breaking field changes between two spec revisions.
- **Markdown docs export / 文档导出**: Produces developer-ready webhook reference documentation.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `build_webhook_spec` | Build a canonical AsyncAPI-lite webhook catalog spec from event definitions. | 从事件定义构建标准轻量 Webhook 规范对象。 |
| `validate_webhook_spec` | Validate event schemas, header contracts, and retry policy bounds. | 校验事件模式、签名请求头及重试策略边界。 |
| `generate_sample_payload` | Generate a deterministic sample webhook payload for a catalog event. | 按事件模式生成确定性示例 Webhook 载荷。 |
| `diff_webhook_specs` | Compare two webhook specs and classify breaking vs non-breaking changes. | 对比两版规范并区分破坏性与非破坏性变更。 |
| `render_spec_markdown` | Export a readable Markdown API reference for the webhook catalog. | 导出可读的 Markdown Webhook 接口文档。 |

## CLI Usage / 命令行用法

```text
python src/webhook_spec_gen.py --list-tools
python src/webhook_spec_gen.py --tool build_webhook_spec --args '{"service":"billing","events":[{"name":"invoice.paid","fields":{"invoice_id":{"type":"string","required":true}}}]}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

result = handle_tool(
    "build_webhook_spec",
    {
        "service": "billing",
        "events": [{"name": "invoice.paid", "fields": {"invoice_id": {"type": "string", "required": True}}}],
    },
)
print(result["ok"], result["result"]["spec"]["event_count"])
```

## License / 开源协议

MIT License - Copyright (c) 2026 SuperAI Open-Source Community.
