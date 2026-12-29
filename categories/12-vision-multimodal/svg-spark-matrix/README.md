# SVG Small-Multiples Spark Grid / SVG 小多图迷你折线矩阵

Pure-Python small-multiples trellis / sparkline grid SVG generator with zero network calls and zero third-party dependencies.
纯 Python 小多图分面与迷你折线矩阵 SVG 生成插件，零网络请求、零第三方依赖。

## Features / 功能特性

- **Per-Facet Stats / 分面指标**: Computes min, max, mean, last value, delta %, volatility, and z-score anomaly indices for every series.
- **Shared vs. Local Scale / 统一与独立刻度**: Detects cross-facet scale skew and lets you render either aligned shared scales or local facet zoom.
- **Mover Ranking / 异动排序**: Ranks facets by absolute % change, volatility, or anomaly count.
- **Accessible Trellis SVG / 无障碍分面 SVG**: Draws responsive multi-column sparkline cards with soft area fills, min/max dots, anomaly rings, delta badges, and `<title>` tooltips in `light`/`dark` themes.
- **Markdown Export / Markdown 导出**: Produces a tidy facet KPI summary table.

## Tools / 工具列表

| Tool | Description / 说明 |
| --- | --- |
| `compute_facet_stats` | Compute min/max/mean/last/delta % and anomalies per facet. / 计算各分面极值、均值、涨跌幅与异常点。 |
| `detect_shared_scale` | Evaluate global bounds vs per-facet range skew. / 评估全局统一纵轴与分面缩放偏差。 |
| `rank_facet_movers` | Sort facets by `abs_delta`, `volatility`, or `anomalies`. / 按涨跌幅、波动率或异常数排序分面。 |
| `render_spark_matrix_svg` | Render accessible dark/light small-multiples trellis SVG. / 渲染明暗主题无障碍小多图迷你折线矩阵 SVG。 |
| `export_facet_markdown` | Export facet metrics as Markdown table. / 导出分面指标汇总 Markdown 表格。 |

## CLI Usage / 命令行用法

```bash
python -m src.svg_spark_matrix --list-tools
python -m src.svg_spark_matrix --tool compute_facet_stats --args '{"facets":{"API":[10,12,11,14,13],"DB":[40,42,41,85,43]}}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

facets = {
    "API QPS": [120, 132, 128, 145, 160],
    "Error %": [0.4, 0.3, 0.5, 2.1, 0.4],
    "Cache Hit": [88, 90, 91, 92, 94],
    "Queue": [12, 15, 14, 18, 11],
}
result = handle_tool(
    "render_spark_matrix_svg",
    {"facets": facets, "cols": 2, "shared_scale": False, "title": "Core Metrics", "theme": "dark"},
)
assert result["ok"] is True
svg_markup = result["result"]["svg"]
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
