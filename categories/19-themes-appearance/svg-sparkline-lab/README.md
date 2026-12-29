# Inline Micro-Chart & Sparkline SVG Lab (`superai-svg-sparkline-lab`)

Pure Python 3.12 stdlib generator for compact accessible inline SVG sparklines and Unicode ASCII trend strips.

纯 Python 3.12 标准库实现的超轻量内联 SVG 迷你趋势图与面积线工坊。

## Chart Types / 支持图表类型

- `line` — Clean stroke polyline with min/max/last dots.
- `area` — Filled translucent area underneath the polyline.
- `bar` — Compact rounded bar sparkline.
- `winloss` — Binary positive/negative outcome ticks around centerline.
- `band` — Line sparkline overlaid on a target reference band `[band_low, band_high]`.

## Tools / MCP 工具

| Tool | Description |
| --- | --- |
| `render_sparkline_svg` | Render an accessible inline SVG sparkline (`line`, `area`, `bar`, `winloss`, `band`). |
| `compute_series_stats` | Compute min, max, mean, delta %, trend direction, and Unicode sparkline preview. |
| `render_sparkline_grid_html` | Build a zero-CDN HTML table pairing metric labels, stats, and inline SVG sparklines. |
| `list_sparkline_types` | List supported sparkline variants and default dimensions/colors. |

## CLI Usage / 命令行用法

```bash
python -m src.svg_sparkline_lab --list-tools

python -m src.svg_sparkline_lab --tool render_sparkline_svg --args '{"values": [12, 18, 15, 24, 21, 30], "kind": "area"}'
```

## License / 许可

MIT — Copyright (c) 2026 SuperAI Open-Source Community.
