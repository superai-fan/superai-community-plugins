# Light/Dark Data-Viz Theme & Axis Style Lab (`superai-chart-theme-forge`)

Pure Python 3.12 stdlib generator and contrast auditor for light/dark chart themes, axes, grids, tooltips, and categorical/sequential ramps.

纯 Python 3.12 标准库实现的浅深双模数据可视化图表主题样式工坊。

## Preset Styles / 内置主题风格

- `executive` — Clean corporate slate + high-readability categorical tones.
- `oceanic` — Cool blue-teal analytical ramp ideal for telemetry and metrics.
- `editorial` — Warm ink + muted earth-and-cobalt tones suited for reports.
- `high_contrast` — Colorblind-friendly Okabe-Ito-inspired series for accessibility-critical charts.

## Tools / MCP 工具

| Tool | Description |
| --- | --- |
| `generate_chart_theme` | Build a complete light or dark chart theme config (canvas, axes, grid, tooltip, categorical/sequential/diverging ramps) with WCAG audit. |
| `audit_chart_theme` | Verify WCAG 2.1 contrast for axis labels, legend text, tooltip text, and series colors against canvas background. |
| `export_chart_theme_css` | Export paired light (`:root`) and dark (`[data-theme="dark"]`) chart theme CSS custom properties. |
| `render_sample_chart_svg` | Render a crisp standalone zero-CDN SVG bar chart previewing the chosen style and mode. |

## CLI Usage / 命令行用法

```bash
python -m src.chart_theme_forge --list-tools

python -m src.chart_theme_forge --tool generate_chart_theme --args '{"style": "executive", "mode": "dark"}'

python -m src.chart_theme_forge --tool export_chart_theme_css --args '{"style": "high_contrast"}'
```

## License / 许可

MIT — Copyright (c) 2026 SuperAI Open-Source Community.
