# Chart Data Sanity Auditor / 图表数据完整性与误用审计器

Pure-Python 3.12 stdlib visualization integrity auditor that catches misleading encodings, truncated axes, broken pie sums, skewed bins, and outlier masking.
纯 Python 3.12 标准库可视化数据完整性审查插件，识别误导性图表编码、截断坐标轴、饼图总和异常与离群点遮蔽。

- Homepage: <https://superai.fan/plugins/chart-data-sanity>
- License: MIT

## Features / 核心功能

- **Pie & Donut Audits**: Detects negative values, non-100% percentage sums, zero totals, and cluttered slice counts.
  **饼图完整性**：检测负值、百分比之和不等于 100%、零总和与过多碎片切片。
- **Truncated Baseline Check**: Flags non-zero bar chart baselines and quantifies visual distortion factor.
  **柱图基线审查**：识别非零基线截断并量化视觉放大失真倍数。
- **Dual-Axis & Histogram Checks**: Flags dual-axis scale mismatch and uneven histogram bin widths.
  **双轴与分箱检测**：识别双轴量纲失真与不等宽直方图分箱。
- **Outlier Masking & Recommendations**: Computes IQR/modified Z-score outliers and recommends better accessible chart types.
  **离群点检测与推荐**：使用 IQR / 修正 Z 分数识别离群点遮蔽并给出更合适的图表建议。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `audit_chart_spec` | Run full data-integrity and visual-misuse audit on a chart specification. |
| `check_pie_integrity` | Check pie/donut values for negatives, sum-to-100, and slice clutter. |
| `check_bar_baseline` | Detect truncated bar-chart baselines and measure visual distortion. |
| `detect_outliers` | Detect IQR and modified Z-score outliers with masking warnings. |
| `recommend_chart_type` | Recommend suitable chart types from a structured data profile. |

## CLI Usage / 命令行用法

```bash
python -m src.chart_data_sanity --list-tools
python -m src.chart_data_sanity --tool check_bar_baseline --args '{"values":[92,95,98],"y_min":90}'
```

## Python API Example / Python 调用示例

```python
from src.chart_data_sanity import handle_tool

out = handle_tool("audit_chart_spec", {
    "chart_type": "pie",
    "values": [40, 35, 10],
    "expects_percent": True,
})
print(out["ok"], out["result"]["verdict"], out["result"]["integrity_score"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
