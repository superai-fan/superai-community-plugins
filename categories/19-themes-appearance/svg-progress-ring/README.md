# Accessible Radial Gauge & Ring SVG Lab (`svg-progress-ring`)

无障碍环形进度条与仪表盘纯 SVG 工坊 — Pure Python 3.12 stdlib MCP plugin generating zero-CDN accessible SVG radial progress rings, 180-degree semi-circle gauges, and concentric multi-ring activity meters with full ARIA semantics.

## Tools / 工具列表

| Tool | Description (EN / ZH) |
| --- | --- |
| `render_radial_ring` | Render a circular SVG progress ring with `role="progressbar"` / 生成环形进度条纯 SVG |
| `render_semi_gauge` | Render a 180-degree semi-circle SVG gauge with `role="meter"` / 生成半圆仪表盘纯 SVG |
| `render_activity_rings` | Render 2–5 concentric KPI activity rings / 生成多层同心活动环纯 SVG |
| `compute_arc_geometry` | Compute circumference, dasharray, and dashoffset math / 计算圆弧描边几何参数 |

## CLI Usage / 命令行用法

```bash
python -m src.svg_progress_ring --list-tools
python -m src.svg_progress_ring --tool render_radial_ring --args '{"value": 76, "label": "Coverage"}'
python -m src.svg_progress_ring --tool render_semi_gauge --args '{"value": 82, "label": "Score"}'
```

## Testing / 测试

```bash
python -m pytest -q
```
