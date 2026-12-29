# Plugin Usage Cohort Analyzer / 插件留存与活跃队列分析器

Pure-Python 3.12 stdlib adoption, retention, funnel, and churn-risk analyzer over aggregated plugin usage tables.
纯 Python 3.12 标准库离线插件留存分析插件，基于聚合数据计算留存矩阵、活跃粘性、激活漏斗与流失风险评级。

- Homepage: <https://superai.fan/plugins/plugin-usage-cohort>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Retention Matrix**: Compute D1, D7, D30 (or custom period) retention percentages and weighted cohort averages.
  **留存矩阵**：计算各队列 D1/D7/D30 留存率及加权均值。
- **Stickiness & Growth**: Evaluate DAU/MAU and WAU/MAU stickiness ratios with health classifications.
  **粘性评估**：评估日活/周活/月活粘性及健康等级。
- **Activation Funnel**: Calculate step-by-step conversion, drop-off counts, and top leak bottleneck.
  **激活漏斗**：定位转化率与最大流失环节。
- **Churn-Risk Ranking**: Rank plugins by retention decay, inactivity, errors, and uninstall rates into risk tiers.
  **流失风险排序**：综合衰减率、错误率与卸载率分级预警。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `compute_retention_matrix` | Compute D1/D7/D30 retention percentages and cohort-weighted averages. |
| `compute_stickiness` | Compute DAU/MAU, WAU/MAU stickiness ratios, and health tier. |
| `analyze_activation_funnel` | Compute step conversion rates, drop-offs, and primary bottleneck step. |
| `rank_churn_risk` | Score and rank plugins by churn-risk tier (`critical`/`high`/`medium`/`low`). |
| `summarize_cohort_report` | Render a concise Markdown summary combining retention, stickiness, and churn. |

## CLI Usage / 命令行用法

```bash
python -m src.plugin_usage_cohort --list-tools
python -m src.plugin_usage_cohort --tool compute_stickiness --args '{"dau": 320, "wau": 680, "mau": 1000}'
```

## Python API Example / Python 调用示例

```python
from src.plugin_usage_cohort import handle_tool

out = handle_tool("compute_retention_matrix", {
    "cohorts": [{"cohort": "2026-W48", "size": 100, "retained": {"d1": 62, "d7": 41, "d30": 24}}]
})
print(out["ok"], out["result"]["weighted_averages"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
