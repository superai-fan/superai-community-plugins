# Sample Event & Webhook Fixture Generator (`superai-webhook-payload-gen`)

Pure Python 3.12 standard-library fixture factory for webhook integration tests. Deterministically produces realistic JSON event envelopes across order, payment, pull-request, deploy, alert, and user-lifecycle domains using RFC 2606 URLs and safe synthetic emails only.

基于 Python 3.12 纯标准库的多场景 Webhook 测试事件样本生成器，可确定性生成订单、支付、PR、发布、告警与用户生命周期等真实感 JSON 夹具，仅使用 RFC 2606 安全域名。

## MCP Tools / 工具清单

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `list_event_catalog` | List all supported webhook event types with sample required fields | 列出全部内置 Webhook 事件类型与必填字段说明 |
| `generate_webhook_fixture` | Generate a deterministic webhook event envelope and headers for one event type | 为指定事件类型生成可复现的 Webhook 载荷与示例请求头 |
| `generate_fixture_batch` | Generate a mixed, chronologically spaced batch of webhook fixtures | 生成按时间递增排列的多场景混合 Webhook 测试夹具批次 |
| `generate_edge_case_variants` | Produce duplicate, out-of-order, missing-field, and stale-timestamp test variants | 生成重复投递、乱序、缺字段与过期时间戳等边界异常样本 |

## CLI Usage / 命令行用法

```bash
python -m src.webhook_payload_gen --list-tools

python -m src.webhook_payload_gen --tool generate_webhook_fixture --args '{"event_type":"order.paid","seed":42}'
```

## License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
