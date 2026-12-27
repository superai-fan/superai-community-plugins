# Flex & Grid Box Layout Solver / Flex/Grid 盒模型约束布局求解器

Pure-Python 3.12 stdlib CSS Flexbox-lite and 2D Grid box-model constraint layout solver with overflow auditing, multi-viewport sweeps, and accessible wireframe SVG previews.
纯 Python 3.12 标准库 Flexbox/Grid 盒模型约束布局求解与线框图 SVG 生成插件，零外部依赖、零网络调用。

- Homepage: <https://superai.fan/plugins/box-layout-solver>
- License: MIT

## Features / 核心功能

- **Flexbox-lite Solver**: Resolves `row` and `column` containers with `grow`, `shrink`, `basis`, `min_size`, `max_size`, `gap`, `padding`, `justify_content`, and `align_items`.
  **Flex 布局求解**：支持行/列方向、伸缩权重、基准尺寸、上下限约束、对齐与间距。
- **2D Grid Solver**: Distributes fixed (`px`) and fractional (`fr`) track definitions with `col_span` and `row_span` placement.
  **二维网格求解**：支持固定像素与 `fr` 比例轨道及跨行跨列元素排布。
- **Overflow & Viewport Audits**: Flags overflows, overlaps, clipping, and zero-area collapses across single or multiple viewport widths.
  **溢出与视口审计**：检测越界溢出、重叠与零面积塌缩，支持多视口响应式对比。
- **Wireframe SVG Output**: Renders clean dark/light accessible wireframes showing padding boxes, dimensions, and highlighted overflow borders.
  **线框图 SVG**：输出带尺寸标注与溢出高亮的无障碍线框图。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `solve_flex_layout` | Solve 1D/cross-axis Flexbox-lite layout constraints into resolved box rects. |
| `solve_grid_2d` | Solve 2D CSS-grid-lite tracks (`px`/`fr`) with `col_span` and `row_span`. |
| `audit_layout_rects` | Audit resolved rects for overflow, overlap, clipping, and zero-area collapses. |
| `render_wireframe_svg` | Render an accessible dark/light wireframe SVG for solved layout rects. |
| `compare_viewports` | Evaluate the same flex layout across multiple viewport widths. |

## CLI Usage / 命令行用法

```bash
python -m src.box_layout_solver --list-tools
python -m src.box_layout_solver --tool solve_flex_layout --args '{"width":600,"height":120,"items":[{"id":"nav","basis":120},{"id":"main","basis":200,"grow":1}]}'
```

## Python API Example / Python 调用示例

```python
from src.box_layout_solver import handle_tool

out = handle_tool("solve_flex_layout", {
    "width": 800,
    "height": 200,
    "gap": 12,
    "padding": 16,
    "items": [{"id": "sidebar", "basis": 200}, {"id": "content", "basis": 300, "grow": 1}],
})
print(out["ok"], out["result"]["overflow_px"], len(out["result"]["rects"]))
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
