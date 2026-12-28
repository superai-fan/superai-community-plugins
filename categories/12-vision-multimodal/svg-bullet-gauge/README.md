# KPI Bullet & Radial Gauge SVG / KPI 子弹图与仪表盘弧形刻度 SVG

Pure-Python 3.12 stdlib Stephen Few KPI bullet-graph and radial-gauge SVG generator with qualitative bands, target markers, and zero network calls.
纯 Python 3.12 标准库 KPI 子弹图与弧形仪表盘 SVG 生成插件，零外部依赖、零网络调用。

- Homepage: <https://superai.fan/plugins/svg-bullet-gauge>
- License: MIT

## Features / 核心功能

- **KPI Band Evaluation**: Scores actual values against `poor`/`satisfactory`/`good` qualitative bands and computes target attainment and deltas.
  **定性区间评估**：根据三档阈值判定 KPI 状态并计算达成率与差值。
- **Bullet & Radial Gauge SVGs**: Renders crisp horizontal bullet graphs, stacked KPI strips, and semicircular radial gauges in `light` or `dark` themes with ARIA labels and `<title>` tooltips.
  **子弹图与弧形仪表**：生成明暗主题无障碍子弹图、多行指标带与半圆仪表盘。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `evaluate_kpi_status` | Classify actual KPI value against qualitative range bands and target. |
| `batch_evaluate_kpis` | Evaluate multiple KPIs and summarize counts per band. |
| `render_bullet_svg` | Render a single Stephen Few horizontal KPI bullet-graph SVG. |
| `render_radial_gauge_svg` | Render an accessible semicircular radial-gauge SVG with threshold arcs. |
| `render_kpi_strip_svg` | Render a stacked multi-row KPI bullet-graph strip SVG. |

## CLI Usage / 命令行用法

```bash
python -m src.svg_bullet_gauge --list-tools
python -m src.svg_bullet_gauge --tool evaluate_kpi_status --args '{"label":"NPS","actual":68,"target":65,"ranges":[30,60,100]}'
```

## Python API Example / Python 调用示例

```python
from src.svg_bullet_gauge import handle_tool

out = handle_tool("render_bullet_svg", {
    "label": "Revenue",
    "actual": 270,
    "target": 250,
    "ranges": [150, 225, 300],
    "unit": "k",
})
print(out["ok"], out["result"]["status"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
