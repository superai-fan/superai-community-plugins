# Monthly Cloud Forecast vs Actual Variance (`finops-budget-var`)

Bilingual FinOps governance engine computing budget-vs-actual variance, mid-month run-rate forecasts, favorable/unfavorable driver rollups, and corrective action triggers per team.

月度云账单预算执行偏差与归因器：核算各业务团队的预算、预测与实际消费差额，支持月中线性外推预测、有利/不利因素归因与分级预警动作生成。

## Tools / 工具列表

1. **`evaluate_budget_variance`** (`核算月度预算执行偏差与评级`): Compares budget, forecast, and actual spend per team, classifying variance as `favorable`, `on_track`, `watch`, or `unfavorable` with corrective triggers.
2. **`project_month_end_run_rate`** (`基于月中进度预测月末账单`): Extrapolates month-to-date spend across elapsed vs total billing days to predict month-end overrun dollars and required daily throttle caps.
3. **`track_forecast_accuracy`** (`评估多期预测准确度 MAPE/Bias`): Computes WAPE, MAPE, mean bias error, and directional hit rate over historical forecast-vs-actual pairs.
4. **`generate_variance_actions`** (`生成超支团队分级纠偏动作清单`): Prioritizes unfavorable teams by overrun USD and assigns concrete governance actions (`freeze_non_prod`, `review_scaling_policy`, `escalate_exec_approval`).

## CLI Usage / 命令行用法

```bash
python -m src.finops_budget_var --list-tools
python -m src.finops_budget_var --tool evaluate_budget_variance --args '{"items":[{"team":"core","budget_usd":10000,"actual_usd":11800}]}'
```

## Testing / 测试

```bash
python -m pytest -q
```
