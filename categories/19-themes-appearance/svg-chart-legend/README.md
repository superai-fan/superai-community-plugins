# Accessible Chart Legend & Swatch SVG Kit (`svg-chart-legend`)

无障碍图表图例与色块组件纯 SVG 套件 — Pure Python 3.12 stdlib MCP plugin generating horizontal, vertical, and wrapped SVG/HTML chart legends that combine distinct colors with geometric shape markers (`circle`, `square`, `triangle`, `diamond`, `dash`, `line`).

## Tools / 工具列表

| Tool | Description (EN / ZH) |
| --- | --- |
| `render_svg_legend` | Render standalone zero-CDN SVG legend in horizontal/vertical/wrapped layout / 生成纯 SVG 图表图例 |
| `render_html_legend` | Render accessible HTML list legend with inline SVG shape swatches / 生成无障碍 HTML 图例组件 |
| `assign_distinct_markers` | Assign colorblind-safe color + geometric shape pairs to series labels / 为系列分配色盲友好颜色与形状组合 |
| `audit_legend_accessibility` | Check contrast and duplicate color+shape encodings in legend items / 审计图例对比度与重复编码 |

## CLI Usage / 命令行用法

```bash
python -m src.svg_chart_legend --list-tools
python -m src.svg_chart_legend --tool assign_distinct_markers --args '{"labels": ["Revenue", "Cost", "Profit"]}'
python -m src.svg_chart_legend --tool render_svg_legend --args '{"items": [{"label": "CPU", "color": "#0072b2", "marker": "circle"}], "layout": "horizontal"}'
```

## Testing / 测试

```bash
python -m pytest -q
```
