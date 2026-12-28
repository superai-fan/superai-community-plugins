# SVG ECDF & KS Comparison / SVG 经验累积分布与 KS 对比图

Pure-Python dual-sample ECDF step-curve and KS-distance comparison SVG generator with zero network calls and zero third-party dependencies.
纯 Python 双样本经验累积分布阶梯图与 KS 距离对比 SVG 生成插件，零网络请求、零第三方依赖。

## Features / 功能特性

- **Exact ECDF Step Curves / 精确阶梯分布**: Computes empirical CDF step points and `p50`/`p90`/`p95`/`p99` quantiles from raw observations.
- **Two-Sample KS Test / 双样本 KS 距离**: Computes exact Kolmogorov-Smirnov `D`, max-gap coordinate `x_max`, asymptotic p-value estimate, and `alpha=0.05` significance verdict.
- **Percentile Shift Matrix / 分位数偏移**: Compares `p10`/`p25`/`p50`/`p75`/`p90`/`p95`/`p99` deltas and percentage changes between baseline and treatment.
- **Accessible SVG / 无障碍 SVG**: Renders dual ECDF step curves, p50/p90/p99 crosshair guides, highlighted KS vertical connector, legend, and `<title>` tooltips in `light`/`dark` themes.
- **Markdown Export / Markdown 导出**: Produces a tidy percentile comparison table.

## Tools / 工具列表

| Tool | Description / 说明 |
| --- | --- |
| `compute_ecdf_curve` | Compute ECDF step points and p50/p90/p95/p99 quantiles. / 计算经验累积分布阶梯点与关键分位数。 |
| `compute_ks_distance` | Compute exact two-sample KS `D`, `x_max`, and p-value approx. / 计算双样本 KS 最大距离、位置与显著性。 |
| `compare_percentile_shift` | Compare baseline vs. treatment percentile deltas and %. / 对比基线与实验组各分位数差值与百分比。 |
| `render_ecdf_svg` | Render accessible dark/light dual-sample ECDF SVG. / 渲染带 KS 连线与分位线的明暗主题 SVG。 |
| `export_ecdf_markdown` | Export percentile shifts as a Markdown table. / 导出分位数对比 Markdown 表格。 |

## CLI Usage / 命令行用法

```bash
python -m src.svg_ecdf_step --list-tools
python -m src.svg_ecdf_step --tool compute_ks_distance --args '{"baseline":[10,12,14,15,18],"treatment":[20,22,25,28,31]}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

result = handle_tool(
    "render_ecdf_svg",
    {
        "baseline": [12, 14, 15, 16, 18, 20, 24],
        "treatment": [9, 10, 11, 12, 13, 15, 17],
        "baseline_label": "Before",
        "treatment_label": "After",
        "title": "Latency ECDF",
        "theme": "dark",
    },
)
assert result["ok"] is True
svg_markup = result["result"]["svg"]
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
