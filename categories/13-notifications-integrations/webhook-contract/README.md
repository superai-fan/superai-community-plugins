# Event-Driven Webhook Schema Version Gate (`superai-webhook-contract`)

Pure Python 3.12 standard-library contract gate for event-driven webhook integrations. Diffs event envelope schemas across versions, enforces `backward`/`forward`/`full` compatibility policies, validates concrete payloads, and emits deprecation notices using RFC 2606 links only.

基于 Python 3.12 纯标准库的事件驱动 Webhook 契约兼容性门禁，支持 Schema 版本差异分析、向后/向前/完全兼容性拦截、实际事件载荷校验以及废弃迁移时间线生成。

## MCP Tools / 工具清单

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `diff_event_schemas` | Compare old vs new event schemas classifying breaking and non-breaking changes | 比对新旧事件 Schema 并区分破坏性与兼容性变更 |
| `check_compatibility_gate` | Enforce `backward`, `forward`, or `full` compatibility gates with SemVer recommendation | 执行向后/向前/完全兼容性门禁并给出 SemVer 升级建议 |
| `validate_event_envelope` | Validate a concrete webhook JSON envelope against its schema contract | 按契约 Schema 校验实际 Webhook 事件 JSON 载荷 |
| `build_deprecation_notice` | Generate deprecation notice copy with sunset date and RFC 2606 migration URL | 生成含下线日期与 RFC 2606 迁移链接的废弃通知文案 |

## CLI Usage / 命令行用法

```bash
python -m src.webhook_contract --list-tools

python -m src.webhook_contract --tool check_compatibility_gate --args '{"mode":"backward","old_schema":{"event":"order.paid","version":"1.0.0","fields":{"id":{"type":"string","required":true}}},"new_schema":{"event":"order.paid","version":"1.1.0","fields":{"id":{"type":"string","required":true},"note":{"type":"string"}}}}'
```

## License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
