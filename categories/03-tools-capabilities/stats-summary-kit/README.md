# Stats Summary & A/B Kit / 描述统计与 A/B 检验工具包

Pure-Python 3.12 stdlib descriptive statistics, outlier detection, correlation, Welch t-test, and A/B sample-size estimator with zero third-party packages and zero network calls.
纯 Python 3.12 标准库描述性统计、异常值检测、相关性分析、Welch t 检验与 A/B 实验样本量估算工具，零外部依赖、零联网调用。

- Homepage: <https://superai.fan>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Descriptive Statistics**: Computes count, sum, mean, median, mode, min/max/range, sample & population variance/stdev, quartiles, IQR, arbitrary percentiles, skewness, and excess kurtosis.
  **描述性统计**：覆盖均值、中位数、众数、方差/标准差、四分位距、任意分位数、偏度与超额峰度。
- **Outlier Detection**: Flags outliers via Tukey IQR fences (`1.5 * IQR` default) or robust Modified Z-score (`MAD`) with exact indices and bounds.
  **异常值检测**：支持 Tukey 箱线图法与稳健 MAD 修正 Z 分数法。
- **Correlation & Regression**: Computes Pearson `r`, tie-adjusted Spearman rank `rho`, covariance, and ordinary least-squares slope, intercept, and `R²`.
  **相关性与线性拟合**：计算皮尔逊/斯皮尔曼相关系数、协方差与最小二乘拟合参数。
- **A/B Testing & Sample Size**: Runs Welch's two-sample t-test (with degrees of freedom, Cohen's `d`, approximate two-sided p-value, and CI) plus two-proportion conversion tests and per-variant sample-size estimation.
  **A/B 检验与样本量估算**：支持 Welch t 检验、转化率双比例 Z 检验以及显著性/功效约束下的样本量规划。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `describe_series` | Compute full descriptive statistics, percentiles, skew, and kurtosis for a numeric list. |
| `detect_outliers` | Detect outliers using Tukey IQR fences or Modified Z-score (MAD). |
| `correlate_series` | Compute Pearson r, Spearman rho, covariance, and OLS linear fit between two lists. |
| `ab_test_welch` | Run Welch's two-sample t-test or two-proportion conversion z-test with CI and effect size. |
| `estimate_sample_size` | Estimate required A/B test sample size per variant for proportion or continuous metrics. |

## CLI Usage / 命令行用法

```bash
python -m src.stats_summary_kit --list-tools
python -m src.stats_summary_kit --tool describe_series --args '{"values": [10, 12, 14, 15, 18, 22, 40]}'
```

## Python API Example / Python 调用示例

```python
from src.stats_summary_kit import handle_tool

out = handle_tool("ab_test_welch", {"control": [10, 11, 9, 10, 12], "treatment": [14, 15, 13, 14, 16]})
print(out["ok"], out["result"]["significant"], out["result"]["p_value_approx"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
