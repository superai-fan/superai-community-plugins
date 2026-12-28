# Plugin Benchmark Differ / 插件性能基准对比器

Compare two plugin latency/memory benchmark snapshots across releases. Pure Python 3.12 standard library, zero network calls.

跨版本插件延迟与内存性能基准快照对比器，纯 Python 3.12 标准库实现，零网络请求。

## Features / 核心功能

- Run pure-Python Welch's t-test (t-stat, Welch-Satterthwaite degrees of freedom, approximate p-value, Cohen's d).
- Compare p50, p90, p95, p99, mean, and stdev deltas across baseline and candidate runs.
- Evaluate multi-benchmark regression gates combining effect size, % threshold, and significance alpha.
- Flag noisy benchmark runs (high coefficient of variation) and Tukey IQR outliers.
- Render structured Markdown release benchmark comparison reports.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `welch_t_compare` | Run Welch's t-test and Cohen's d on two sample arrays. | 对两组采样执行 Welch t 检验与效应量计算。 |
| `compare_percentiles` | Compare p50/p90/p95/p99 and mean percentage deltas. | 对比 p50/p90/p95/p99 与均值百分比变化。 |
| `evaluate_regression_gate` | Gate a suite of benchmarks for statistically significant regressions. | 按显著性与阈值门禁评估多基准回归状态。 |
| `detect_outlier_samples` | Identify IQR outliers and coefficient-of-variation noise. | 识别 IQR 离群点与高波动噪声采样。 |
| `render_bench_diff_report` | Render a Markdown benchmark comparison table and verdict. | 输出 Markdown 格式的基准对比表格与门禁结论。 |

## CLI Usage / 命令行用法

```bash
python -m src.plugin_bench_diff --list-tools
python -m src.plugin_bench_diff --tool compare_percentiles --args '{"baseline": [10, 11, 10, 12, 11], "candidate": [14, 15, 13, 16, 15]}'
```

## Python API / Python 调用示例

```python
from src.plugin_bench_diff import handle_tool

res = handle_tool(
    "welch_t_compare",
    {"baseline": [10.1, 10.3, 9.9, 10.2, 10.0], "candidate": [12.4, 12.6, 12.1, 12.5, 12.3]},
)
print(res["ok"], res["result"]["significant"], res["result"]["pct_change"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
