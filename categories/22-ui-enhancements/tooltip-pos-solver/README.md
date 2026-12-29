# Viewport-Aware Popover & Tooltip Placement (`superai-tooltip-pos-solver`)

## English

Pure Python 3.12 standard-library MCP plugin for computing viewport-aware tooltip and popover coordinates with flip/shift collision avoidance, arrow alignment offsets, multi-placement ranking, and zero-CDN SVG diagrams.

### Tools

- `solve_popover_position`: Calculate exact `(x, y)` coordinates, flip fallback (`top`/`bottom`/`left`/`right` with `-start`/`-end` variants), cross-axis shift clamping, and arrow offset.
- `evaluate_all_placements`: Score and rank all 12 standard placements for zero overflow and available margin.
- `check_tooltip_collisions`: Detect overlaps between concurrent open popovers and viewport edge clippings.
- `render_placement_svg`: Render a zero-CDN inline SVG diagram illustrating the viewport, anchor, placed popover, and pointer arrow.

### CLI Usage

```bash
python -m src.tooltip_pos_solver --list-tools
python -m src.tooltip_pos_solver --tool solve_popover_position --args '{"anchor":{"x":100,"y":12,"width":80,"height":32},"popover":{"width":200,"height":90},"viewport":{"width":640,"height":480},"placement":"top"}'
python -m src.tooltip_pos_solver --tool evaluate_all_placements --args '{"anchor":{"x":20,"y":20,"width":60,"height":30},"popover":{"width":180,"height":80},"viewport":{"width":400,"height":300}}'
python -m src.tooltip_pos_solver --tool check_tooltip_collisions --args '{"rects":[{"id":"p1","x":10,"y":10,"width":120,"height":60},{"id":"p2","x":80,"y":40,"width":120,"height":60}],"viewport":{"width":360,"height":240}}'
python -m src.tooltip_pos_solver --tool render_placement_svg --args '{"anchor":{"x":180,"y":120,"width":80,"height":32},"popover":{"width":160,"height":70},"viewport":{"width":480,"height":300},"placement":"bottom"}'
```

---

## 中文说明

纯 Python 3.12 标准库实现的视口感知悬浮窗与提示框定位求解器，零外部依赖、零 CDN 资源。

### 工具列表

- `solve_popover_position`：基于锚点、悬浮窗与视口矩形计算精确坐标，自动执行翻转避障（flip）、边界平移（shift）与箭头偏移计算。
- `evaluate_all_placements`：一次评估并排序全部 12 种标准方位，推荐最佳无溢出放置位置。
- `check_tooltip_collisions`：检测多个同时打开的悬浮窗之间的碰撞重叠与视口越界。
- `render_placement_svg`：导出零 CDN 内联 SVG 定位示意图。

### 命令行用法

```bash
python -m src.tooltip_pos_solver --list-tools
python -m src.tooltip_pos_solver --tool solve_popover_position --args '{"anchor":{"x":40,"y":10,"width":80,"height":32},"popover":{"width":160,"height":80},"viewport":{"width":400,"height":300},"placement":"top"}'
```

### License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
