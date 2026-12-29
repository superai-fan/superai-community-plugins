# Webhook Idempotency & Ordering Test Lab / Webhook 幂等键与乱序投递测试实验室

`superai-webhook-idemp-qa` is a pure Python 3.12 stdlib MCP plugin that simulates duplicate, delayed, and out-of-order webhook deliveries to validate idempotency keys, per-entity sequence watermarks, and state convergence.

`superai-webhook-idemp-qa` 是一个纯 Python 3.12 标准库、零外部依赖的 MCP 插件，用于模拟重复与乱序 Webhook 投递，检验幂等键策略、序列水位线以及最终状态一致性。

## MCP Tools / 工具列表

| Tool | Description |
| --- | --- |
| `generate_delivery_chaos` | Expands canonical webhook events into a deterministic stream with duplicates, delays, and reorderings. |
| `simulate_idempotent_consumer` | Replays a delivery stream through idempotency-store and sequence-watermark guards and records decisions. |
| `verify_state_convergence` | Compares naive vs guarded consumer final entity state against the ground-truth ordered log. |
| `audit_idempotency_key_spec` | Audits candidate idempotency key fields for collision, mutability, and TTL-window risks. |

## CLI Usage / 命令行用法

```bash
python -m src.webhook_idemp_qa --list-tools
python -m src.webhook_idemp_qa --tool simulate_idempotent_consumer --args '{"deliveries":[{"event_id":"e1","entity_id":"ord-1","seq":1,"state":"created"},{"event_id":"e1","entity_id":"ord-1","seq":1,"state":"created"}]}'
```

## Zero-Trust Guarantee / 零信任声明

- 100% Python 3.12 standard library (`json`, `argparse`, `random`, `sys`, `typing`).
- Zero network calls, zero file writes, zero external dependencies.
