# AI FinOps Spend Anomaly Detector / AI 算力消费异常检测器

`superai-finops-anomaly-eye` is a pure Python stdlib MCP plugin for AI FinOps spend monitoring, anomaly detection, root-cause diagnostics, and month-end burn-rate forecasting.

`superai-finops-anomaly-eye` 是一个纯 Python 标准库实现的 MCP 插件，用于 AI 算力消费监控、异常尖峰检测、根因诊断以及月末燃烧率与预算预测。

## Tools / 工具列表

1. **`detect_spend_anomalies`** — Detect spend spikes/drops across daily or hourly usage records using rolling `zscore`, `mad`, `iqr`, or `ensemble` consensus.
   - 使用滚动 `zscore`、`mad`、`iqr` 或集成策略 `ensemble` 检测消费尖峰与异常下跌。
2. **`diagnose_cost_drivers`** — Diagnose retry-loop storms, token inflation, cache-hit degradation, and model tier drift between baseline and target usage windows.
   - 对比基线与目标窗口，诊断重试风暴、Token 膨胀、缓存命中率下滑和模型档位漂移。
3. **`forecast_month_end_burn`** — Project month-end total spend using linear run-rate, EWMA trend, and weekday seasonality weighting, returning budget breach risk and recommended daily cap.
   - 基于线性流速、指数加权移动平均（EWMA）与工作日权重预测月末总消费，输出超支风险及建议日限额。
4. **`generate_finops_report`** — Run anomaly detection, cost-driver diagnostics, and burn-rate forecasting in one call and produce a prioritized remediation summary.
   - 一键执行异常检测、成本归因与月末预测，生成按优先级排序的治理建议报告。

## CLI Usage / 命令行用法

```bash
python -m src.finops_anomaly_eye --list-tools

python -m src.finops_anomaly_eye --tool detect_spend_anomalies --args '{"records":[{"timestamp":"2026-12-01","cost_usd":12.0},{"timestamp":"2026-12-02","cost_usd":11.5},{"timestamp":"2026-12-03","cost_usd":12.3},{"timestamp":"2026-12-04","cost_usd":11.8},{"timestamp":"2026-12-05","cost_usd":12.1},{"timestamp":"2026-12-06","cost_usd":48.0}],"method":"ensemble","window_size":5}'
```

## Testing / 测试

```bash
python -m pytest -q
```

## Security & Privacy / 安全与隐私

- 100% Python 3.12 stdlib, zero external dependencies, zero network calls.
- All computations run locally on caller-provided JSON billing records.
