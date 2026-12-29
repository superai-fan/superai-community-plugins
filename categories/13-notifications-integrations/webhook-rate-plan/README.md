# Outbound Webhook Concurrency & Queue Planner (`superai-webhook-rate-plan`)

Pure Python 3.12 standard-library capacity planner and queue simulator for outbound webhook delivery fleets. Uses Little's Law worker-pool sizing, fair multi-tenant concurrency allocation, discrete-tick burst queue simulation, and retry-budget policy guidance.

基于 Python 3.12 纯标准库的出站 Webhook 并发队列与限流规划器，支持利特尔法则工作池测算、多租户并发隔离分配、突发流量排队仿真以及重试预算策略建议。

## MCP Tools / 工具清单

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `size_worker_pool` | Calculate worker concurrency, retry-amplified load, and queue memory headroom | 计算工作池并发数、重试放大负载与队列内存预留 |
| `allocate_tenant_concurrency` | Fairly partition shared pool slots across tenants with floors and burst caps | 按保底与权重公平切分多租户出站并发槽位并防止饥饿 |
| `simulate_outbound_queue` | Simulate per-tick delivery queue backlog under traffic spikes and failure retries | 仿真突发流量与失败重试下的出站队列积压与延迟 |
| `plan_burst_backoff` | Recommend throttle, concurrency-cap, and retry-budget settings from load profile | 根据负载与排队指标生成限流、退避与重试预算建议 |

## CLI Usage / 命令行用法

```bash
python -m src.webhook_rate_plan --list-tools

python -m src.webhook_rate_plan --tool size_worker_pool --args '{"peak_eps":150,"avg_latency_ms":280,"failure_rate_pct":8,"target_utilization":0.7}'
```

## License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
