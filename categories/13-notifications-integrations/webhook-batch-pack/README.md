# Webhook Event Batching & Byte-Cap Packer / Webhook 批量事件合包与体积上限封包器

`superai-webhook-batch-pack` is a pure Python 3.12 stdlib MCP plugin that packs outbound webhook events into byte-bounded and count-bounded JSON batches while preserving per-partition ordering, quarantining oversized payloads, and measuring delivery call reduction.

`superai-webhook-batch-pack` 是一个纯 Python 3.12 标准库、零外部依赖的 MCP 插件，用于按字节与条数上限打包出站 Webhook 事件流、保障分区保序并计算调用削减收益。

## MCP Tools / 工具列表

| Tool | Description |
| --- | --- |
| `pack_webhook_batches` | Packs events into size/count-bounded envelopes with optional partition ordering and oversized quarantine. |
| `estimate_batch_savings` | Compares single-event vs batched HTTP call counts, envelope overhead, and byte utilization. |
| `unpack_and_verify_batches` | Unpacks envelopes verifying event counts, SHA-256 digests, and per-partition order preservation. |
| `tune_batch_limits` | Sweeps candidate `(max_batch_bytes, max_events)` settings to recommend an efficient packing config. |

## CLI Usage / 命令行用法

```bash
python -m src.webhook_batch_pack --list-tools
python -m src.webhook_batch_pack --tool pack_webhook_batches --args '{"events":[{"id":"e1","partition":"t1","payload":{"a":1}},{"id":"e2","partition":"t1","payload":{"a":2}}],"max_batch_bytes":1024,"max_events":10}'
```

## Zero-Trust Guarantee / 零信任声明

- 100% Python 3.12 standard library (`hashlib`, `json`, `argparse`, `sys`, `typing`).
- Zero network calls, zero file writes, zero external dependencies.
