# Observability Log & Metric Ingestion Calc (`cloud-log-cost`)

Bilingual FinOps calculator for observability spend: daily log ingestion & hot/cold retention storage, high-cardinality custom metric series explosion, trace sampling savings, and log drop-rule simulations.

可观测性日志与指标采集存储成本测算器：综合日增日志 GB、热/冷留存周期、自定义指标高基数膨胀与链路采样率，量化过滤丢弃与分层留存带来的账单节省。

## Tools / 工具列表

1. **`estimate_observability_bill`** (`测算可观测性月度与年度账单`): Computes monthly cost breakdown for log ingestion, hot/cold storage, custom metric series, and distributed traces.
2. **`simulate_log_drop_rules`** (`模拟日志分级过滤与采样省费`): Evaluates dropping debug/info/healthcheck noise streams or sampling verbose events, showing retained vs dropped GB and dollar savings.
3. **`analyze_metric_cardinality`** (`审计高基数指标标签膨胀成本`): Identifies high-cardinality label combinations (`user_id`, `request_id`, etc.) driving custom metric series bills and estimates savings from removing them.
4. **`compare_retention_tiers`** (`对比热存与冷归档留存组合成本`): Compares keeping all logs hot vs shifting older windows to cold object storage across candidate hot-day cutoffs.

## CLI Usage / 命令行用法

```bash
python -m src.cloud_log_cost --list-tools
python -m src.cloud_log_cost --tool estimate_observability_bill --args '{"daily_log_gb":50,"hot_retention_days":30,"custom_metric_series":25000}'
```

## Testing / 测试

```bash
python -m pytest -q
```
