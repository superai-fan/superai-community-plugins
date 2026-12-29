# Webhook Event Filter & Subscription Rule QA / Webhook 事件过滤与订阅规则审计器

`superai-webhook-filter-qa` is a pure Python 3.12 stdlib MCP plugin that audits webhook subscription filter patterns (exact, prefix, and glob rules) against event catalogs to detect dead filters, overly broad wildcards, duplicate deliveries, and rule overlaps.

`superai-webhook-filter-qa` 是一个纯 Python 3.12 标准库、零外部依赖的 MCP 插件，用于审计 Webhook 订阅过滤规则的零命中死规则、过宽通配符与重复投递重叠风险。

## MCP Tools / 工具列表

| Tool | Description |
| --- | --- |
| `evaluate_subscription_filters` | Matches every subscription rule against the event catalog and flags dead or wildcard patterns. |
| `detect_duplicate_deliveries` | Finds events delivered multiple times to the same endpoint across overlapping subscriptions. |
| `optimize_filter_list` | Simplifies redundant glob/exact patterns into a minimal equivalent subscription list. |
| `render_filter_audit_md` | Renders a Markdown summary of subscription coverage, dead rules, and overlaps. |

## CLI Usage / 命令行用法

```bash
python -m src.webhook_filter_qa --list-tools
python -m src.webhook_filter_qa --tool evaluate_subscription_filters --args '{"catalog":["order.paid","order.refunded"],"subscriptions":[{"id":"s1","endpoint":"https://hooks.example.org/a","patterns":["order.*"]}]}'
```

## Zero-Trust Guarantee / 零信任声明

- 100% Python 3.12 standard library (`fnmatch`, `json`, `argparse`, `sys`, `typing`).
- Zero network calls, zero file writes, zero external dependencies.
- Uses RFC 2606 example links only (`https://hooks.example.org`).
