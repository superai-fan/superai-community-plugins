# Billing Anomaly Threshold & Alert Tuner / 账单异常告警阈值与误报调优器

`superai-cost-alert-tuning` is a pure Python stdlib MCP plugin for backtesting and tuning FinOps billing alert rules (`absolute_usd`, `percent_jump`, `seasonal_baseline`, and `hybrid_and`) against historical spend series and labeled anomalies.

`superai-cost-alert-tuning` 是一个纯 Python 标准库实现的 MCP 插件，用于回测与调优账单异常告警规则（绝对金额、环比涨幅、季节基线与组合策略），在保障尖峰召回率的同时最大化压低误报率。

## Tools / 工具列表

1. **`backtest_alert_rule`** — Replay a single alert rule over historical spend records with labeled anomaly indices, reporting TP/FP/FN, precision, recall, F1, and alert fatigue rate.
   - 在带标注历史消费上回测单条规则，输出 TP/FP/FN、精确率、召回率、F1 与告警频率。
2. **`sweep_optimal_threshold`** — Sweep candidate thresholds across a rule family to pick the optimal setting balancing recall floor and precision/F1 score.
   - 扫描候选阈值并筛选满足召回底线下的最优 F1/低误报阈值。
3. **`compare_rule_families`** — Benchmark `absolute_usd`, `percent_jump`, `seasonal_baseline`, and `hybrid_and` rules side-by-side on the same historical trace.
   - 横向对比四类告警策略在同一历史账单上的表现。
4. **`recommend_alert_config`** — Run automated tuning and emit a ready-to-apply alert configuration JSON with suppression guidance.
   - 一键执行自动调优并输出可直接落地的告警配置 JSON 与降噪建议。

## CLI Usage / 命令行用法

```bash
python -m src.cost_alert_tuning --list-tools

python -m src.cost_alert_tuning --tool backtest_alert_rule --args '{"series":[100,102,98,101,99,240,100],"labeled_anomalies":[5],"rule_type":"percent_jump","threshold":40}'
```

## Testing / 测试

```bash
python -m pytest -q
```

## Security & Privacy / 安全与隐私

- 100% Python 3.12 stdlib, zero external dependencies, zero network access.
- Executes locally on caller-provided spend series.
