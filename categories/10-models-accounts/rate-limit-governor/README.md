# Rate Limit Governor / 双维 RPM/TPM 限流与公平调度器

**ID:** `superai-rate-limit-governor`  
**Category:** 模型与账号接入  
**Execution Mode:** `hybrid`  
**Compat:** `superai`, `mcp`, `SuperAI`  
**License:** MIT

## Overview / 简介

Rate Limit Governor enforces dual RPM (requests per minute) and TPM (tokens per minute) quotas using stateless token-bucket and sliding-window algorithms. It supports per-tenant quotas, burst multipliers, accurate `retry_after_s` computation, traffic simulation, and Jain's fairness index reporting.

双维 RPM/TPM 限流与公平调度器基于无状态令牌桶与滑动窗口算法，提供租户级请求数与 Token 配额控制、突发容量管理、精确 `retry_after_s` 计算、流量仿真与 Jain 公平性评估。

## Features / 核心特性

- **Dual RPM + TPM gating / 双维配额控制**: Evaluates both request rate and token volume simultaneously before admitting traffic.
- **Token bucket & sliding window / 令牌桶与滑动窗口**: Choose `token_bucket`, `sliding_window`, or strict `dual` enforcement mode.
- **Burst control / 突发控制**: Configurable burst multiplier caps short traffic spikes without starving sustained throughput.
- **Fairness metrics / 公平性指标**: Computes Jain's fairness index and per-tenant admission ratios from live or simulated usage.

## Tool Specs / 工具接口 (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `check_and_consume` | Decide admission for a tenant request, compute `retry_after_s`, and return updated limiter state. |
| `simulate_traffic` | Replay a request stream against tenant quotas and summarize throttling and fairness metrics. |
| `compute_fairness` | Calculate Jain's fairness index and share distribution from per-tenant usage counts. |

## CLI Usage / 命令行用法

```text
python src/rate_limit_governor.py --list-tools
python src/rate_limit_governor.py --tool check_and_consume --args '{"tenant_id":"team-a","tokens":500,"quota":{"rpm":60,"tpm":10000,"burst_multiplier":1.5},"now_ts":100}'
```

## Python API Example / Python 调用示例

```python
from src.rate_limit_governor import handle_tool

decision = handle_tool(
    "check_and_consume",
    {"tenant_id": "team-a", "tokens": 1200, "quota": {"rpm": 30, "tpm": 5000}, "now_ts": 0.0},
)
assert decision["ok"] is True and decision["result"]["allowed"] is True
```

## Links & License / 链接与许可证

- Portal: <https://superai.fan>
- Source: <https://github.com/superai-fan>
- License: MIT (`Copyright (c) 2026 SuperAI Open-Source Community`)
