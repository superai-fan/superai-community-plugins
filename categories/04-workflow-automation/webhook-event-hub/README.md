# Webhook Event Hub (`webhook-event-hub`)

[SuperAI Plugin Directory](https://superai.fan) · [GitHub](https://github.com/superai-fan)

## Overview / 简介

**EN:** Pure Python 3.12 standard-library offline webhook processing hub providing constant-time HMAC-SHA256 signature verification, replay-window checks, wildcard topic routing, JSON path payload mapping, and dead-letter queue (DLQ) management. Zero network calls.

**中文：** 纯 Python 3.12 标准库离线 Webhook 事件中心，提供常量时间 HMAC-SHA256 签名验证、防重放时间窗检查、通配符主题路由、JSON 路径载荷转换及死信队列（DLQ）管理，零网络调用。

## Features / 核心特性

- Constant-time HMAC-SHA256 verification (`hmac.compare_digest`) with optional `timestamp` tolerance
- Topic router supporting single-level (`*`) and multi-level (`#`) dot-delimited wildcards
- Declarative JSON path payload transformer (`data.items.0.name`)
- Dead-letter queue operations: `enqueue`, `list`, `retry`, `purge`
- 支持防重放校验与可插拔回调的离线事件处理管线

## MCP / SuperAI Tools

| Tool | Description |
|------|-------------|
| `verify_webhook` | Verify an HMAC-SHA256 signature and optional timestamp replay window. |
| `route_event` | Match an event topic against wildcard routing rules and optionally transform payload. |
| `transform_payload` | Extract and remap fields from a JSON payload via dotted/indexed path expressions. |
| `manage_dlq` | Enqueue, list, dequeue/retry, or purge dead-letter queue entries. |

## CLI Usage / 命令行使用

```bash
python src/webhook_event_hub.py --list-tools
python src/webhook_event_hub.py --tool transform_payload --args '{"payload": {"user": {"id": 7}}, "mapping": {"uid": "user.id"}}'
```

## Python API Example

```python
from webhook_event_hub import handle_tool

res = handle_tool("route_event", {"topic": "order.created", "routes": [{"pattern": "order.*", "target": "orders_svc"}]})
print(res)
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
