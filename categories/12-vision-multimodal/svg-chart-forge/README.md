# SVG Chart Forge / 无障碍 SVG 图表工坊

Pure-Python 3.12 stdlib accessible SVG chart generator with zero external dependencies and zero network calls.
纯 Python 3.12 标准库无障碍 SVG 图表生成插件，零外部依赖、零网络调用。

- Homepage: <https://superai.fan/plugins/svg-chart-forge>
- License: MIT

## Features / 核心功能

- **6 Chart Types**: Vertical bar, horizontal bar, multi-series line/area, scatter/bubble, pie/donut, and compact sparklines.
  **6 类图表**：垂直柱状图、水平条形图、多序列折线/面积图、散点/气泡图、饼图/环形图及迷你趋势图。
- **Auto-Scaling Axes**: Uses a 1-2-5 nice-number tick algorithm for readable grids and bounds.
  **自动刻度**：基于 1-2-5 规整步长算法自动计算坐标轴范围与刻度线。
- **Accessibility & Safety**: Emits `role="img"`, `<title>`, `<desc>`, `aria-labelledby`, and `<title>` tooltips with strict XML escaping and no active script elements.
  **无障碍与安全**：输出完整 ARIA 属性与 `<title>` 提示，所有文本均严格 XML 转义，不含任何脚本元素。
- **Themes & Legends**: Built-in `light` and `dark` palettes with automatic multi-series legends.
  **主题与图例**：内置明暗配色方案与多序列图例。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `render_bar_chart` | Render vertical or horizontal single/grouped bar chart SVG. |
| `render_line_chart` | Render single/multi-series line or area chart SVG. |
| `render_scatter_chart` | Render X/Y scatter or bubble chart SVG with grouping. |
| `render_pie_chart` | Render pie or donut chart SVG with percentages and legend. |
| `render_sparkline` | Render compact inline sparkline SVG (`line`, `area`, or `bar`). |

## CLI Usage / 命令行用法

```bash
python -m src.svg_chart_forge --list-tools
python -m src.svg_chart_forge --tool render_bar_chart --args '{"labels":["Q1","Q2"],"series":[{"name":"Rev","values":[12,19]}],"title":"Quarterly"}'
```

## Python API Example / Python 调用示例

```python
from src.svg_chart_forge import handle_tool

out = handle_tool("render_pie_chart", {
    "items": [{"label": "Web", "value": 60}, {"label": "Mobile", "value": 40}],
    "title": "Traffic Share",
    "donut_ratio": 0.5,
})
print(out["ok"], out["result"]["chart_type"], len(out["result"]["svg"]))
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
