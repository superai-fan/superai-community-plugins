# Dead-Letter Webhook Replay & Batch Planner (`superai-webhook-replay-log`)

Pure Python 3.12 standard-library planner for safe dead-letter webhook recovery. Filters and deduplicates failed event logs, preserves per-entity ordering inside rate-capped batches, audits idempotency TTL coverage, and generates SHA-256 checksummed replay manifests. Zero network calls.

基于 Python 3.12 纯标准库的死信 Webhook 重放与批次节流规划器，支持失败日志过滤去重、按业务键保序限速分批、幂等窗口安全审计及带校验和的重放清单生成。

## MCP Tools / 工具清单

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `filter_failed_events` | Filter failed webhook logs by status code/type/time and deduplicate by idempotency key | 按状态码/事件类型/时间筛选失败日志并按幂等键去重 |
| `plan_replay_batches` | Group replay events into rate-capped FIFO-ordered batches with scheduled timestamps | 按速率上限与业务键顺序规划定时重放批次 |
| `audit_idempotency_safety` | Check whether failed events remain inside the receiver idempotency TTL window | 审计待重放事件是否仍处于接收端幂等键 TTL 保护窗口内 |
| `build_replay_manifest` | Emit a SHA-256 checksummed replay plan manifest ready for review | 生成含 SHA-256 校验和与汇总信息的完整重放计划清单 |

## CLI Usage / 命令行用法

```bash
python -m src.webhook_replay_log --list-tools

python -m src.webhook_replay_log --tool build_replay_manifest --args '{"events":[{"event_id":"e1","status_code":503,"timestamp":"2026-06-29T10:00:00Z"}],"replay_start":"2026-06-29T10:30:00Z","batch_size":10,"interval_seconds":30}'
```

## License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
