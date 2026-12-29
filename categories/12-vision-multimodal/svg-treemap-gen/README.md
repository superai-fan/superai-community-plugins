# Squarified Treemap SVG Generator / 矩形树图布局求解与 SVG 生成器

Pure-Python 3.12 stdlib squarified treemap solver and accessible hierarchical SVG generator with zero external dependencies and zero network calls.
纯 Python 3.12 标准库平方化矩形树图布局求解与 SVG 生成插件，零外部依赖、零网络调用。

- Homepage: <https://superai.fan/plugins/svg-treemap-gen>
- License: MIT

## Features / 核心功能

- **Squarified Layout Solver**: Computes aspect-ratio-optimal rectangles using the Bruls-Huizinga-van Wijk squarified algorithm.
  **平方化布局**：基于经典 Squarified 算法生成接近正方形的高可读矩形。
- **Algorithm Benchmarks**: Compares `squarified` vs `slice_and_dice` mean and worst-case aspect ratios.
  **长宽比对比**：对比不同切分算法的平均与最差长宽比。
- **Accessible Hierarchical SVG**: Groups items by category with color palettes, label-fit suppression on tiny cells, `<title>` tooltips, and dark/light themes.
  **无障碍层级 SVG**：支持分组着色、极小单元格文字抑制与悬停提示。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `compute_treemap_rects` | Compute squarified or slice-and-dice treemap rectangles for items. |
| `compute_hierarchy_totals` | Sum nested tree values and report group shares. |
| `render_treemap_svg` | Render an accessible dark/light hierarchical treemap SVG. |
| `compare_aspect_ratios` | Benchmark `squarified` vs `slice_and_dice` layout aspect ratios. |
| `filter_top_groups` | Collapse small tail items below `min_share` into an `Other` bucket. |

## CLI Usage / 命令行用法

```bash
python -m src.svg_treemap_gen --list-tools
python -m src.svg_treemap_gen --tool compute_treemap_rects --args '{"items":[{"label":"A","value":40},{"label":"B","value":30},{"label":"C","value":20}],"width":400,"height":300}'
```

## Python API Example / Python 调用示例

```python
from src.svg_treemap_gen import handle_tool

out = handle_tool("render_treemap_svg", {
    "items": [
        {"label": "API", "value": 45, "group": "Backend"},
        {"label": "DB", "value": 30, "group": "Backend"},
        {"label": "UI", "value": 25, "group": "Frontend"},
    ],
    "title": "Cost Breakdown",
})
print(out["ok"], out["result"]["rect_count"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
