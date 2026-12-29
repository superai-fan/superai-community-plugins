# Multi-Axis Spider / Radar Chart SVG Lab (`svg-radar-chart`)

**多维能力雷达图与对比多边形纯 SVG 工坊** — Pure Python 3.12 stdlib engine computing normalized polygon geometry and rendering multi-series radar/spider charts as standalone zero-CDN SVG diagrams in light or dark theme.

## MCP Tools

- `compute_radar_metrics`: normalizes multi-series axis scores to `[0, 1]`, computes weighted totals, identifies each series' strongest/weakest axis, and ranks series.
- `render_radar_svg`: generates a zero-CDN SVG spider chart with concentric rings, radial spokes, axis labels, translucent polygons, vertex dots, and legends.
- `render_radar_markdown`: emits a Markdown multi-axis comparison table highlighting leaders per dimension.
- `compare_two_series`: computes axis-by-axis deltas between a baseline and candidate series.

## CLI Usage

```bash
python -m src.svg_radar_chart --list-tools
python -m src.svg_radar_chart --tool compute_radar_metrics --args '{"axes": ["Speed", "Cost", "Quality"], "series": [{"name": "A", "values": [80, 70, 90]}]}'
```

## 中文说明

纯 Python 标准库多维雷达图引擎，支持自定义量程归一化、多系列半透明对比多边形、暗亮双主题零依赖 SVG 输出及维度胜出者汇总表。
