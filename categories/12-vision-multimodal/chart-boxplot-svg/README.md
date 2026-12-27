# Statistical Boxplot SVG Generator / 统计箱线图与分布点图 SVG 生成器

Pure-Python 3.12 stdlib statistical boxplot and strip-distribution SVG generator with zero external dependencies and zero network calls.
纯 Python 3.12 标准库统计箱线图与分布散点 SVG 生成插件，零外部依赖、零网络调用。

- Homepage: <https://superai.fan/plugins/chart-boxplot-svg>
- License: MIT

## Features / 核心功能

- **Five-Number & Tukey Stats**: Computes min, Q1, median, Q3, max, IQR, Tukey whiskers, mean, stdev, and outliers per group.
  **统计摘要**：计算最小值、四分位数、IQR 须线、均值、标准差与 Tukey 离群点。
- **Accessible Boxplot SVGs**: Renders dark/light SVG charts with boxes, whiskers, median lines, mean diamonds, optional jittered strip points, outlier markers, and `<title>` tooltips.
  **无障碍箱线图 SVG**：支持箱体、须线、均值菱形、抖动散点与离群点标记。
- **Skew & Group Comparison**: Classifies Bowley skewness, ranks groups by median/spread, and exports GFM Markdown summary tables.
  **偏度与组间对比**：计算 Bowley 偏度、组间排序并导出 Markdown 五数概括表。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `compute_boxplot_stats` | Compute quartiles, IQR whiskers, mean, stdev, and Tukey outliers per group. |
| `render_boxplot_svg` | Render an accessible dark/light boxplot SVG with optional strip points. |
| `compare_groups` | Rank groups by median and spread with pairwise median shifts. |
| `detect_skew_and_spread` | Classify Bowley skewness and relative spread per group. |
| `export_summary_table` | Export a GFM Markdown five-number summary table. |

## CLI Usage / 命令行用法

```bash
python -m src.chart_boxplot_svg --list-tools
python -m src.chart_boxplot_svg --tool compute_boxplot_stats --args '{"groups":[{"name":"A","values":[10,12,14,15,18,40]}]}'
```

## Python API Example / Python 调用示例

```python
from src.chart_boxplot_svg import handle_tool

out = handle_tool("render_boxplot_svg", {
    "groups": [
        {"name": "Control", "values": [12, 14, 15, 16, 18, 19]},
        {"name": "Treatment", "values": [15, 18, 20, 22, 24, 38]},
    ],
    "show_strip": True,
})
print(out["ok"], out["result"]["group_count"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
