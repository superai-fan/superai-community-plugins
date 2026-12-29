# Radar & Spider Chart SVG Forge / 多维雷达图归一化与 SVG 生成器

Pure-Python 3.12 stdlib multi-series normalized radar/spider chart SVG generator with profile comparison metrics and zero network calls.
纯 Python 3.12 标准库多序列归一化雷达图 SVG 生成与维度画像对比插件，零外部依赖、零网络调用。

- Homepage: <https://superai.fan/plugins/svg-radar-polygon>
- License: MIT

## Features / 核心功能

- **Per-Axis Normalization**: Scales heterogeneous dimensions onto `[0, 1]` using explicit min/max bounds or auto bounds, with optional `invert` (`lower_is_better`).
  **分轴归一化**：支持自定义/自动上下限及反向指标归一化。
- **Polygon Area & Profile Metrics**: Computes normalized radar polygon area ratio, mean score, strongest/weakest axes, and pairwise deltas.
  **面积与画像指标**：计算归一化多边形面积占比、强弱维度与双序列差异。
- **Accessible Radar SVGs**: Renders dark/light polygon or circular grids, spoke axes, semi-transparent fills, legend swatches, and `<title>` tooltips.
  **无障碍雷达图 SVG**：支持多边形/圆形同心网格、半透明填充、图例与安全转义。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `validate_radar_spec` | Validate axes count (`>= 3`), bounds, and series lengths. |
| `normalize_radar_data` | Normalize multi-series axis values onto `[0, 1]` with optional inversion. |
| `compute_radar_metrics` | Compute polygon area ratio, mean score, and strongest/weakest axes. |
| `compare_profiles` | Compute per-axis deltas between two named series. |
| `render_radar_svg` | Render an accessible dark/light radar/spider SVG chart. |

## CLI Usage / 命令行用法

```bash
python -m src.svg_radar_polygon --list-tools
python -m src.svg_radar_polygon --tool compute_radar_metrics --args '{"axes":["Speed","Quality","Cost"],"series":[{"name":"A","values":[8,9,7]}]}'
```

## Python API Example / Python 调用示例

```python
from src.svg_radar_polygon import handle_tool

out = handle_tool("render_radar_svg", {
    "axes": [{"label": "Speed", "max": 10}, {"label": "Quality", "max": 10}, {"label": "Reliability", "max": 10}],
    "series": [{"name": "v1", "values": [7, 8, 9]}, {"name": "v2", "values": [9, 8.5, 9.5]}],
    "title": "Model Comparison",
})
print(out["ok"], out["result"]["series_count"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
