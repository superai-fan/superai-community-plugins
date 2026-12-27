# Idempotent Event Stream & Outbox Simulator (`superai-event-dedup-window`)

Pure Python 3.12 standard-library simulator for reliable event-driven architectures. Models at-least-once delivery, sliding-window deduplication, out-of-order watermark lateness, transactional outbox relay cycles, and safe DLQ replay batching.

基于 Python 3.12 纯标准库的幂等事件去重窗口与发件箱模拟器，支持至少一次投递去重、乱序水位线迟到判定、事务发件箱轮询模拟与死信重放规划。

## MCP Tools / 工具清单

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `simulate_dedup_stream` | Process events through a sliding dedup window and out-of-order watermark | 模拟滑动幂等去重窗口与水位线迟到死信路由 |
| `simulate_outbox_relay` | Simulate transactional outbox relay polling, retries, lag, and DLQ overflow | 模拟事务发件箱轮询发布、失败重试、积压与死信溢出 |
| `evaluate_watermark_lag` | Compute event-time lag percentiles and recommend `allowed_lateness_seconds` | 计算事件延迟分位与乱序率，推荐最佳水位线容忍时长 |
| `plan_dlq_replay` | Filter poison messages and build ordered, rate-capped DLQ replay batches | 过滤毒丸消息并生成按序限速的死信重放批次计划 |

## CLI Usage / 命令行用法

```bash
python -m src.event_dedup_window --list-tools

python -m src.event_dedup_window --tool simulate_outbox_relay --args '{"pending_events":50,"batch_size":15,"failure_rate_pct":10,"max_retries":3,"seed":42}'
```

## License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
