# UI Spacing & Alignment Grid Auditor / UI 间距网格与对齐偏差审计器

Pure-Python 3.12 stdlib UI layout auditor checking 4px/8px base grids, sub-pixel coordinates, alignment near-misses, gutter consistency, and snapping fixes with accessible SVG overlays.
纯 Python 3.12 标准库 UI 间距与对齐网格审计插件，零外部依赖、零网络调用。

- Homepage: <https://superai.fan/plugins/layout-grid-audit>
- License: MIT

## Features / 核心功能

- **4px/8px Grid Auditing**: Flags sub-pixel positions, off-grid coordinates/dimensions, overlaps, and produces a grid compliance score (0–100).
  **基准网格校验**：检测亚像素坐标、偏离网格尺寸与元素重叠并给出合规评分。
- **Auto-Snapping**: Snaps coordinates and sizes to the nearest, floor, or ceiling multiple of the chosen base grid unit.
  **自动吸附修正**：支持按最近/向下/向上取整对齐到网格倍数值。
- **Alignment & Gutter Checks**: Spots 1–3px alignment near-misses and measures horizontal/vertical gutter variance.
  **对齐与间距检查**：发现微小对齐偏移并评估元素间距一致性。
- **Overlay SVG Preview**: Renders dark/light accessible SVGs overlaying grid lines and highlighting off-grid boxes.
  **叠加预览 SVG**：输出网格线与异常高亮的可访问 SVG 预览图。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `audit_spacing_grid` | Audit box coordinates and sizes against a base grid unit (`4`, `8`, etc.). |
| `snap_to_grid` | Snap box positions and dimensions to multiples of `grid_unit`. |
| `check_alignment_lines` | Detect shared alignment axes and 1–3px near-miss misalignments. |
| `measure_gutters` | Measure horizontal/vertical gutters between adjacent elements and variance. |
| `render_grid_audit_svg` | Render an accessible dark/light SVG overlay highlighting off-grid defects. |

## CLI Usage / 命令行用法

```bash
python -m src.layout_grid_audit --list-tools
python -m src.layout_grid_audit --tool audit_spacing_grid --args '{"grid_unit":8,"boxes":[{"id":"card","x":16,"y":18,"width":120,"height":80}]}'
```

## Python API Example / Python 调用示例

```python
from src.layout_grid_audit import handle_tool

out = handle_tool("snap_to_grid", {
    "grid_unit": 8,
    "boxes": [{"id": "btn", "x": 15, "y": 22, "width": 98, "height": 34}],
})
print(out["ok"], out["result"]["boxes"][0])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
