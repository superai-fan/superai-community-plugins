# Scalar Field Contour Map SVG / 二维标量场等高线与高程带 SVG 生成器

Pure-Python 3.12 stdlib 2D scalar-field contour map generator using marching-squares-lite edge interpolation with zero external dependencies and zero network calls.
纯 Python 3.12 标准库二维标量场等高线与高程带 SVG 生成插件，零外部依赖、零网络调用。

- Homepage: <https://superai.fan/plugins/svg-contour-grid>
- License: MIT

## Features / 核心功能

- **Marching-Squares Isolines**: Extracts linearly interpolated contour line segments across arbitrary threshold levels.
  **等高线提取**：基于轻量 Marching Squares 线性插值提取指定阈值的等值线段。
- **Filled Elevation Bands & SVG**: Renders quantized elevation bands, crisp contour strokes, legends, and `<title>` tooltips in `light`/`dark` themes.
  **高程带与 SVG**：渲染分层高程色带、清晰等高线及无障碍图例。
- **Peak/Valley & Smoothing**: Identifies local extrema and applies optional 3×3 box smoothing passes.
  **峰谷检测与平滑**：识别局部极大/极小点并支持 3×3 邻域平滑滤波。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `compute_field_stats` | Compute min/max/mean/range, auto contour levels, and steepest gradient cell. |
| `extract_contour_segments` | Extract marching-squares contour line segments per threshold level. |
| `render_contour_svg` | Render an accessible dark/light elevation-band and isoline contour SVG. |
| `sample_field_peaks` | Detect local maxima (peaks) and local minima (valleys) in a 2D grid. |
| `smooth_field_grid` | Apply 3x3 box smoothing pass(es) to a 2D scalar grid. |

## CLI Usage / 命令行用法

```bash
python -m src.svg_contour_grid --list-tools
python -m src.svg_contour_grid --tool compute_field_stats --args '{"grid":[[0,1,0],[1,4,1],[0,1,0]]}'
```

## Python API Example / Python 调用示例

```python
from src.svg_contour_grid import handle_tool

out = handle_tool("render_contour_svg", {
    "grid": [[0, 1, 2, 1], [1, 3, 5, 2], [1, 4, 6, 2], [0, 1, 2, 0]],
    "levels": 5,
    "title": "Surface Map",
})
print(out["ok"], out["result"]["segment_count"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
