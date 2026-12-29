# Webhook Retry & Queue Planner / Webhook 重试队列规划器

Pure-Python 3.12 stdlib webhook delivery queue simulator, jittered retry schedule builder, analytic latency/drop calculator, and policy auditor.
纯 Python 3.12 标准库 Webhook 投递队列仿真、抖动重试计划生成、延迟与丢弃率分析及策略审计插件。

- Homepage: <https://superai.fan/plugins/webhook-retry-plan>
- License: MIT

## Features / 核心功能

- **Jittered Retry Schedule**: Builds deterministic `exponential` or `linear` webhook delivery retry timelines with `none`/`full`/`equal` jitter and DLQ cutoffs.
  **抖动重试计划**：支持确定性种子生成指数/线性重试时间表与死信截止时间。
- **Delivery Queue Simulator**: Simulates per-endpoint rate caps, FIFO ordering per endpoint, retryable vs non-retryable HTTP statuses, and dead-letter capture.
  **投递队列仿真**：支持端点级限速、分区顺序保序、HTTP 状态码重试判断与死信归集。
- **Latency & Drop Analytics**: Estimates expected delivery latency, DLQ drop rate, amplification factor, and required worker throughput.
  **延迟与丢弃率分析**：解析计算平均投递延迟、死信率、流量放大倍数与吞吐需求。
- **Policy Audit & Tier Templates**: Detects common retry anti-patterns and outputs ready-to-use `realtime`/`standard`/`bulk` delivery tiers.
  **策略审计与分层模板**：识别重试反模式并生成实时、标准与批量三档投递策略模板。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `build_retry_schedule` | Build a deterministic webhook retry schedule with optional jitter and DLQ cutoff. |
| `simulate_delivery_queue` | Simulate webhook deliveries with rate caps, ordering, and DLQ handling. |
| `estimate_queue_metrics` | Estimate expected latency, drop rate, and required delivery throughput. |
| `audit_webhook_policy` | Audit a webhook retry/DLQ configuration for anti-patterns. |
| `plan_endpoint_tiers` | Generate recommended `realtime`, `standard`, and `bulk` webhook policies. |

## CLI Usage / 命令行用法

```bash
python -m src.webhook_retry_plan --list-tools
python -m src.webhook_retry_plan --tool estimate_queue_metrics --args '{"events_per_sec": 20, "failure_prob": 0.15, "max_attempts": 5}'
```

## Python API Example / Python 调用示例

```python
from src.webhook_retry_plan import handle_tool

out = handle_tool(
    "build_retry_schedule",
    {"max_attempts": 5, "base_delay_sec": 5, "jitter": "full", "seed": 42},
)
print(out["ok"], out["result"]["attempt_count"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
