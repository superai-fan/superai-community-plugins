# Webhook Ack SLA Auditor / Webhook 确认延迟与风暴审计器

Offline webhook receiver SLA and p99 ack-latency auditor built with pure Python 3.12 stdlib (zero network calls).

纯 Python 3.12 标准库实现的离线 Webhook 接收端 SLA 与确认延迟审计工具，零网络调用。

## Features / 核心特性

- **Percentile ack-latency auditing / 分位延迟审计**: Computes p50/p95/p99/max ack latency per handler endpoint and flags sync handlers breaching sender timeouts.
- **Retry-storm amplification / 重试风暴仿真**: Models compounding load as timed-out deliveries re-enter across retry rounds.
- **Queue-offload sizing / 异步解耦收益**: Compares synchronous processing vs fast enqueue ack (`202 Accepted`) and computes SLA compliance recovery.
- **Burst drop prediction / 突发丢包预测**: Estimates queue overflow and drop percentages under peak event surges.
- **Markdown SLA report / 报告导出**: Produces readable endpoint scorecards and remediation summaries.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `audit_ack_latency` | Compute p50/p95/p99 ack latencies and timeout breach rates per handler. | 计算各处理器 p50/p95/p99 确认延迟与超时率。 |
| `simulate_retry_storm` | Model retry-amplified request volume over consecutive delivery rounds. | 仿真多轮重试下的请求放大与风暴系数。 |
| `estimate_queue_offload` | Compare sync handler latency against fast async enqueue ack gains. | 对比同步处理与异步入队确认的 SLA 收益。 |
| `predict_burst_drops` | Estimate dropped deliveries under surge load and finite worker capacity. | 预测突发流量与有限并发下的丢包率。 |
| `render_sla_markdown` | Render a concise Markdown SLA and retry-storm report. | 输出简洁的 Markdown 确认延迟与风暴报告。 |

## CLI Usage / 命令行用法

```text
python src/webhook_ack_sla.py --list-tools
python src/webhook_ack_sla.py --tool audit_ack_latency --args '{"samples":[{"endpoint":"orders","latency_ms":120}],"timeout_ms":3000}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

res = handle_tool(
    "audit_ack_latency",
    {"samples": [{"endpoint": "orders", "latency_ms": 120}, {"endpoint": "orders", "latency_ms": 4500}], "timeout_ms": 3000},
)
print(res["ok"], res["result"]["breaching_endpoints"])
```

## License / 开源协议

MIT License - Copyright (c) 2026 SuperAI Open-Source Community.
