# On-Call Stipend Calculator / 值班津贴与升级成本计算器

Pure-Python 3.12 stdlib `Decimal`-exact calculator for on-call stipends, weekend/holiday multipliers, paging-hour overtime, budget variance, and team payout equity.
纯 Python 3.12 标准库高精度 `Decimal` 值班津贴、周末/节假日倍率、响应加班费、预算差异与团队发放公平性计算工具。

- Homepage: <https://superai.fan/plugins/oncall-cost-calc>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Exact `Decimal` Stipend Math**: Calculates standby base pay, weekday/weekend/holiday multipliers, per-page bonuses, and incident overtime hours with banker/half-up rounding.
  **高精度津贴核算**：计算待命基础费、日期倍率、单次响应补贴与加班工时费。
- **Budget Variance Tracking**: Compares projected team compensation against a budget ceiling with utilization % and overage alerts.
  **预算差异监控**：核对预估总支出与预算上限并标记超支金额。
- **Payout Equity Analysis**: Computes Gini coefficient and payout shares across responders to spot unbalanced burdens.
  **发放公平性分析**：通过基尼系数与占比识别补贴分配失衡。
- **Policy Scenario Comparison & Markdown**: Compares multiple stipend policies side-by-side and renders clean payout summary tables.
  **多方案对比与表格导出**：横向对比不同津贴制度并生成 Markdown 汇总表。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `calculate_oncall_stipend` | Compute per-responder standby, multiplier, page-bonus, and overtime pay. |
| `check_budget_variance` | Compare total on-call compensation against a target budget cap. |
| `compute_equity_summary` | Compute payout Gini coefficient, share %, and min/max/mean metrics. |
| `compare_compensation_policies` | Compare total spend across multiple stipend policy scenarios. |
| `render_payroll_markdown` | Render a Markdown on-call compensation summary table. |

## CLI Usage / 命令行用法

```bash
python -m src.oncall_cost_calc --list-tools
python -m src.oncall_cost_calc --tool calculate_oncall_stipend --args '{"shifts": [{"responder": "alice", "hours": 24, "day_type": "weekend", "paged_hours": 2}]}'
```

## Python API Example / Python 调用示例

```python
from src.oncall_cost_calc import handle_tool

out = handle_tool("calculate_oncall_stipend", {"shifts": [{"responder": "alice", "hours": 12, "day_type": "holiday", "paged_hours": 1}]})
print(out["ok"], out["result"]["total_cost"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
