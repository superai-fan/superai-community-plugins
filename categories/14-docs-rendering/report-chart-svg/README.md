# Pure-SVG Data Report Chart Engine / 纯 SVG 数据报表图表引擎

**Plugin ID:** `superai-report-chart-svg`  
**Category:** 文档与渲染  
**Execution Mode:** `cloud_mcp`  
**License:** MIT

## Overview / 简介

Zero-dependency pure Python 3.12 SVG chart rendering engine supporting bar, grouped bar, horizontal bar, line, area (including stacked & smooth curves), donut/pie, and scatter/bubble charts with Heckbert nice-tick axis scaling, optional OLS linear regression trendlines, legends, data labels, accessibility tags, and light/dark/slate themes.

零依赖纯 Python 3.12 标准库 SVG 图表渲染引擎，支持柱状图、分组柱状图、横向柱状图、折线图、面积图（支持堆叠与平滑曲线）、环形图/饼图及散点/气泡图，内置智能刻度缩放、最小二乘回归趋势线、图例、数值标签、无障碍标签与多套明暗主题。

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `render_bar_chart` | Render vertical/horizontal single or grouped bar charts in pure SVG. | 渲染纵向/横向单系列或分组柱状图纯 SVG。 |
| `render_line_area_chart` | Render multi-series line or area charts with optional stacking and smoothing. | 渲染多系列折线图或面积图（支持堆叠与平滑曲线）。 |
| `render_donut_chart` | Render donut or pie charts with center KPI callout and percentage legend. | 渲染环形图或饼图，含中心指标文字与占比图例。 |
| `render_scatter_chart` | Render scatter or bubble charts with dual nice-tick axes and optional regression line. | 渲染散点图或气泡图，含双轴智能刻度与可选线性回归拟合线。 |

## CLI Usage / 命令行用法

```bash
python -m src.report_chart_svg --list-tools

python -m src.report_chart_svg --tool render_bar_chart --args '{"title":"Q4 Sales","labels":["Oct","Nov","Dec"],"series":[{"name":"Rev","values":[120,150,185]}],"theme":"dark"}'

python -m src.report_chart_svg --tool render_donut_chart --args '{"title":"Share","slices":[{"label":"Cloud","value":60},{"label":"Edge","value":40}]}'
```

## Testing / 测试

```bash
python -m pytest -q
```
