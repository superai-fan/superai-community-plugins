# SLO Error-Budget Burn-Rate Alert Modeler (`superai-sla-error-budget`)

Pure Python 3.12 standard-library modeler for SLO error budgets and multi-window multi-burn-rate alerting. Computes minute/event budgets, generates 1h/6h/3d page and ticket threshold matrices, evaluates observed error ratios, and projects budget exhaustion timing.

基于 Python 3.12 纯标准库的 SLO 错误预算消耗速率告警建模器，支持计算时间与事件错误预算、生成 1h/6h/3d 多窗口多速率告警矩阵、评估当前触发状态及预测预算耗尽时间。

## MCP Tools / 工具清单

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `compute_error_budget` | Calculate SLO error budget in minutes and events, consumption, and freeze flag | 计算 SLO 时间与事件错误预算、已消耗比例及发布冻结建议 |
| `build_burn_rate_matrix` | Emit multi-window multi-burn-rate alert thresholds (1h/5m, 6h/30m, 3d/6h) | 生成 1h/5m、6h/30m、3d/6h 多窗口多速率告警阈值矩阵 |
| `evaluate_burn_alerts` | Evaluate observed short/long-window error rates against burn-rate rules | 根据长短窗口观测错误率评估寻呼与工单告警是否触发 |
| `project_budget_exhaustion` | Forecast hours/days until budget depletion under current burn rate | 按当前消耗速率预测错误预算耗尽时间与应对策略 |

## CLI Usage / 命令行用法

```bash
python -m src.sla_error_budget --list-tools

python -m src.sla_error_budget --tool build_burn_rate_matrix --args '{"slo_target_pct":99.9,"window_days":30}'
```

## License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
