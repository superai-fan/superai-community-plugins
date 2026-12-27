# Budget Circuit Guard / 预算熔断守卫

[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](https://github.com/superai-fan)

- **Plugin ID**: `superai-budget-circuit-guard`
- **Category**: `用量与计费`
- **Execution Mode**: `hybrid`
- **Compatibility**: `superai`, `mcp`, `dsh`
- **Homepage**: [https://superai.fan/plugins/budget-circuit-guard](https://superai.fan/plugins/budget-circuit-guard)

## Overview / 概述

**Budget Circuit Guard** protects AI workloads from runaway spend with a deterministic pure-Python 3.12 stdlib circuit breaker. It tracks daily, monthly, and per-tenant spend, transitions through `CLOSED`, `WARN`, `THROTTLE`, and `OPEN` states, forecasts burn rates and time-to-exhaustion, and recommends model downgrade tiers when thresholds are approached.

**预算熔断守卫**采用纯 Python 3.12 标准库实现确定性预算状态机，覆盖日/月/租户预算监控，自动判定 `CLOSED`（正常）、`WARN`（软告警）、`THROTTLE`（限流）、`OPEN`（硬熔断）状态，计算消耗速率与耗尽预测，并给出模型降级建议。

## Features / 核心功能

- Multi-scope evaluation: daily, monthly, and per-tenant caps (strictest state wins).
- Configurable soft-warning, throttle, and hard-trip thresholds with downgrade ladders.
- Linear & trailing-window burn-rate forecasting with time-to-exhaustion estimates.
- Batch event-stream simulator emitting allow/throttle/block decisions per tenant.

## MCP / DSH / SuperAI Tools

| Tool Name | Purpose |
|---|---|
| `evaluate_budget_state` | Evaluate current spend against limits and emit circuit-breaker state and downgrade advice. |
| `forecast_burn_rate` | Project end-of-period spend, overage risk, and estimated time-to-exhaustion. |
| `simulate_tenant_guard` | Replay spend events across multiple tenants and return gating decisions. |

## CLI Usage / 命令行用法

```bash
python src/budget_circuit_guard.py --list-tools
python src/budget_circuit_guard.py --tool evaluate_budget_state --args '{"daily_spend":42,"daily_limit":50,"monthly_spend":600,"monthly_limit":1000}'
```

## Python API Example / Python 调用示例

```python
from src.budget_circuit_guard import handle_tool

res = handle_tool("evaluate_budget_state", {
    "daily_spend": 46.0,
    "daily_limit": 50.0,
    "monthly_spend": 700.0,
    "monthly_limit": 1000.0,
})
print(res["result"]["state"], res["result"]["recommended_tier"])
```

## License / 许可证

Released under the MIT License. Maintained by the [SuperAI Open-Source Community](https://github.com/superai-fan) ([https://superai.fan](https://superai.fan)).
