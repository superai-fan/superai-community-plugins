# Retry & Circuit Breaker Flow / 重试熔断限流模拟器

Pure-Python 3.12 stdlib resilience policy simulator and calculator for workflows and service integrations.
纯 Python 3.12 标准库弹性策略模拟与计算插件，面向工作流与服务调用稳定性治理。

- Homepage: <https://superai.fan/plugins/retry-circuit-flow>
- License: MIT

## Features / 核心功能

- **Backoff Schedule Generator**: Generates `constant`, `linear`, `exponential`, `fibonacci`, and `decorrelated_jitter` schedules with optional `none`, `full`, or `equal` jitter and deterministic seeding.
  **退避计划生成**：支持恒定、线性、指数、斐波那契与去相关抖动退避，可配置确定性随机种子与上限。
- **Circuit Breaker Simulator**: Deterministic `closed` / `open` / `half_open` state machine over outcome sequences with optional failure/success thresholds, sliding window, and recovery timeout.
  **熔断器状态机模拟**：基于结果序列确定性推演关闭、开启与半开状态流转与拦截统计。
- **Rate Limiter Simulator**: Simulates `token_bucket` and `sliding_window` limiters across global or per-key request timelines with `retry_after` calculations.
  **限流模拟器**：支持全局或按维度键的令牌桶与滑动窗口限流仿真并输出重试等待时间。
- **SLA Retry Budget & Policy Audit**: Computes load amplification, retry-storm risk, worst-case delay, and flags resilience anti-patterns.
  **SLA 重试预算与策略体检**：计算流量放大系数、重试风暴风险与最坏尾延迟，并给出治理建议。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `generate_backoff_schedule` | Generate backoff retry delays with jitter and cumulative wait stats. |
| `simulate_circuit_breaker` | Simulate deterministic circuit-breaker transitions on outcome events. |
| `simulate_rate_limiter` | Simulate token-bucket or sliding-window rate limiting on request timestamps. |
| `analyze_retry_budget` | Compute SLA retry budget, load amplification, and storm risk. |
| `evaluate_resilience_policy` | Audit a combined retry, circuit-breaker, and rate-limit configuration. |

## CLI Usage / 命令行用法

```bash
python -m src.retry_circuit_flow --list-tools
python -m src.retry_circuit_flow --tool generate_backoff_schedule --args '{"strategy": "exponential", "attempts": 5, "base_delay_ms": 200, "jitter": "full", "seed": 42}'
```

## Python API Example / Python 调用示例

```python
from src.retry_circuit_flow import handle_tool

out = handle_tool(
    "simulate_circuit_breaker",
    {"outcomes": ["failure", "failure", "failure", "success"], "failure_threshold": 3},
)
print(out["ok"], out["result"]["final_state"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
