# Webhook Delivery & Retry Backoff Simulator (`superai-webhook-retry-sim`)

Pure Python 3.12 standard-library simulator for webhook reliability engineering. Zero network calls, deterministic seeded jitter simulation, and RFC 2606 example endpoints only.

基于 Python 3.12 纯标准库的 Webhook 投递可靠性与重试退避模拟器，无任何网络请求，支持可复现的抖动退避模拟与 RFC 2606 示例端点校验。

## MCP Tools / 工具清单

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `simulate_retry_schedule` | Simulate exponential backoff schedules with `none`, `full`, `equal`, or `decorrelated` jitter | 模拟无抖动/全抖动/等抖动/去相关抖动的指数退避重试时间表 |
| `plan_dlq_thresholds` | Recommend DLQ routing, circuit-breaker, and alert thresholds from endpoint metrics | 根据失败率、排队深度与重试耗尽情况生成死信队列与熔断阈值建议 |
| `simulate_idempotency_window` | Evaluate event streams against an idempotency-key TTL deduplication window | 模拟幂等键 TTL 去重窗口，统计重复拦截、过期重放与内存估算 |
| `estimate_delivery_sla` | Estimate eventual delivery probability, expected attempts, and SLA window attainment | 估算最终投递成功率、平均重试次数与 SLA 时间窗口达成率 |

## CLI Usage / 命令行用法

```bash
python -m src.webhook_retry_sim --list-tools

python -m src.webhook_retry_sim --tool simulate_retry_schedule --args '{"endpoint_url":"https://hooks.example.org/events","base_delay_seconds":2,"max_delay_seconds":120,"max_attempts":6,"jitter":"full","seed":42}'
```

## License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
