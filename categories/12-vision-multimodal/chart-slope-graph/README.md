# Slopegraph & Dumbbell Chart SVG / 前后对比斜率图与哑铃图 SVG 生成器

Pure-Python 3.12 stdlib before-vs-after slopegraph and dumbbell variance chart SVG generator with rank-swap detection and zero network calls.
纯 Python 3.12 标准库前后对比斜率图与哑铃图 SVG 生成插件，零外部依赖、零网络调用。

- Homepage: <https://superai.fan/plugins/chart-slope-graph>
- License: MIT

## Features / 核心功能

- **Rank Shift & Inversion Analysis**: Computes deltas, % changes, before/after rankings, rank swaps, and top gainers/decliners.
  **排名变动分析**：计算差值、变化率、名次升降与反转配对。
- **Slopegraph & Dumbbell SVGs**: Renders dark/light accessible SVGs with highlighted movers, value labels, `<title>` tooltips, and GFM Markdown export.
  **斜率图与哑铃图 SVG**：输出明暗主题无障碍 SVG 与 Markdown 对比表。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `compute_slope_metrics` | Compute deltas, % changes, rankings, and biggest movers. |
| `find_rank_swaps` | Detect item pairs whose relative rank inverted between periods. |
| `render_slopegraph_svg` | Render an accessible dark/light two-period slopegraph SVG. |
| `render_dumbbell_svg` | Render an accessible dark/light horizontal dumbbell variance SVG. |
| `export_slope_markdown` | Export a GFM Markdown before-vs-after comparison table. |

## CLI Usage / 命令行用法

```bash
python -m src.chart_slope_graph --list-tools
python -m src.chart_slope_graph --tool compute_slope_metrics --args '{"items":[{"label":"Alpha","before":60,"after":82},{"label":"Beta","before":75,"after":70}]}'
```

## Python API Example / Python 调用示例

```python
from src.chart_slope_graph import handle_tool

out = handle_tool("render_dumbbell_svg", {
    "items": [
        {"label": "API", "before": 120, "after": 85},
        {"label": "Web", "before": 60, "after": 95},
    ],
    "before_label": "v1",
    "after_label": "v2",
})
print(out["ok"], out["result"]["item_count"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
