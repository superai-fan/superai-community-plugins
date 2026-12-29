# SLO Error-Budget Burn Engine (`superai-sla-budget-burn`)

Pure-stdlib SRE error-budget calculator implementing Google-SRE-style multi-window multi-burn-rate alerting, exhaustion ETAs, freeze gates, and recovery planning.

纯标准库 SRE 错误预算燃烧率计算器，支持多窗口多燃烧率告警、耗尽时间估算、发布冻结门禁与恢复窗口规划。

## Features / 功能特性

- **Error Budget Calculation / 错误预算计算**: Converts SLO availability targets and window lengths into allowed error fractions, downtime minutes, and request budgets.
- **Multi-Window Burn Alerts / 多窗口燃烧告警**: Evaluates fast-burn page rules (`1h/5m` 14.4x, `6h/30m` 6x) and slow-burn ticket rules (`3d/6h` 1x) without false pages.
- **Exhaustion ETA / 耗尽 ETA**: Projects remaining hours/days until budget depletion at the current burn rate.
- **Freeze Gate & Recovery / 冻结门禁与恢复**: Recommends release actions (`ship`, `canary_only`, `freeze`) and computes how long clean traffic takes to restore target budget headroom.
- **Policy Audit / 策略审计**: Flags unrealistic SLO targets, overly tight alert thresholds, and missing slow-burn rules.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `compute_error_budget` | Compute allowed error fraction and downtime budget | 计算允许错误率、宕机分钟数与请求预算 |
| `evaluate_burn_alerts` | Evaluate multi-window fast/slow burn-rate alerts | 评估多窗口快慢燃烧率告警触发状态 |
| `estimate_exhaustion_eta` | Project budget depletion time at current burn rate | 估算当前燃烧率下的预算耗尽时间 |
| `evaluate_freeze_gate` | Compute release freeze-gate verdict and recovery | 计算发布冻结门禁决策与恢复周期 |
| `audit_slo_policy` | Audit SLO target and alert-window definitions | 审计 SLO 目标与告警窗口定义 |

## CLI Usage / 命令行用法

```text
python -m src.sla_budget_burn --list-tools
python -m src.sla_budget_burn --tool compute_error_budget --args '{"slo_target":0.999,"window_days":30}'
```

## Python API Example / Python 调用示例

```python
from sla_budget_burn import handle_tool

res = handle_tool(
    "evaluate_burn_alerts",
    {
        "slo_target": 0.999,
        "window_days": 30,
        "window_error_rates": {"5m": 0.02, "30m": 0.015, "1h": 0.016, "6h": 0.008, "3d": 0.0005},
    },
)
print(res["result"]["page_firing"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
