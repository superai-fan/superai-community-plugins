# Webhook Delivery Scorecard / Webhook 投递可靠性评分卡

Pure-Python 3.12 stdlib reliability scorecard and HTTP/TLS/timeout analytics engine for webhook delivery logs and dead-letter queues.
纯 Python 3.12 标准库 Webhook 投递日志与死信队列可靠性评分卡及熔断/重试调优分析工具。

- Homepage: <https://superai.fan/plugins/webhook-dlq-report>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Per-Endpoint Outcome Aggregation**: Buckets `2xx`, `3xx`, `4xx`, `5xx`, `timeout`, and `tls_error` deliveries, computing success rate, SLO nines, avg attempts, and p95 latency.
  **端点结果聚合**：汇总各状态码与网络/TLS 异常，输出成功率、几个 9、平均重试与 P95 延迟。
- **Flaky Endpoint Ranking**: Ranks unhealthy destinations by SLO deficit and flags endpoints warranting circuit breaking.
  **波动端点排序**：按可用率缺口排序并标记建议熔断的异常目标。
- **Actionable Retry & Circuit Tuning**: Tailors recommendations for `404`/`410`, `401`/`403`, `429`, `5xx`, `timeout`, and `tls_error` patterns.
  **重试与熔断调优建议**：针对不同失败模式输出精准排查与限流退避策略。
- **Fleet SLO Report & Markdown Scorecard**: Generates global error-budget burn summaries and publishable Markdown tables.
  **全局 SLO 报告与 Markdown 评分卡**：生成整体错误预算消耗与可直接分享的表格报告。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `aggregate_endpoint_outcomes` | Aggregate HTTP/timeout/TLS outcomes, latency p95, and nines per endpoint. |
| `rank_flaky_endpoints` | Rank flaky endpoints by SLO deficit and circuit-breaker recommendation. |
| `recommend_retry_adjustments` | Generate tailored retry/circuit/auth/TLS tuning recommendations. |
| `compute_delivery_slo_report` | Compute fleet-wide delivery SLO compliance and error-budget burn. |
| `render_scorecard_markdown` | Render a clean Markdown reliability scorecard table. |

## CLI Usage / 命令行用法

```bash
python -m src.webhook_dlq_report --list-tools
python -m src.webhook_dlq_report --tool compute_delivery_slo_report --args '{"deliveries": [{"endpoint": "ep-a", "status": 200, "latency_ms": 120}]}'
```

## Python API Example / Python 调用示例

```python
from src.webhook_dlq_report import handle_tool

rows = [{"endpoint": "ep-a", "status": 200, "latency_ms": 95}, {"endpoint": "ep-b", "status": 503, "latency_ms": 1400}]
out = handle_tool("compute_delivery_slo_report", {"deliveries": rows, "target_slo_pct": 99.0})
print(out["ok"], out["result"]["fleet_success_pct"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
