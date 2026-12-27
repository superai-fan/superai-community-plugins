# Bezier Geom 2D / 二维贝塞尔曲线几何工具

Pure-Python 2D quadratic and cubic Bezier curve geometry library implementing de Casteljau evaluation and subdivision, Gauss-Legendre quadrature arc length, analytical tight bounding boxes, signed curvature & inflection points, and recursive bounding-box curve intersections.

纯 Python 二维二次与三次贝塞尔曲线几何工具，实现 de Casteljau 求值与细分、Gauss-Legendre 数值弧长积分、解析紧包围盒、有符号曲率与拐点检测，以及递归包围盒曲线求交。

## Features / 核心功能

- **Evaluate & Split (`eval_split`)**: Exact de Casteljau point, tangent, normal, and left/right sub-curve control points at parameter `t`.
- **Arc Length (`arc_length`)**: High-accuracy composite 8-point Gauss-Legendre quadrature arc length plus uniform arc-length sample points.
- **Tight Bounding Box (`tight_bbox`)**: Analytical derivative-root extrema yielding exact axis-aligned min/max bounding box and extrema `t` parameters.
- **Curvature & Inflections (`curvature_analysis`)**: Signed curvature `κ(t)`, radius of curvature, min/max curvature samples, and cubic inflection parameters `t ∈ (0, 1)`.
- **Curve Intersections (`intersect_curves`)**: Recursive tight-bbox subdivision finding approximate intersection points `(x, y, t1, t2)` between two Bezier curves.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `eval_split` | Evaluate point/tangent and split via de Casteljau | de Casteljau 求值、切线与左右细分 |
| `arc_length` | Compute Gauss-Legendre arc length and samples | Gauss-Legendre 弧长计算与重采样 |
| `tight_bbox` | Exact analytical tight bounding box | 解析求导计算精确紧包围盒 |
| `curvature_analysis` | Curvature profile and cubic inflection points | 曲率采样与三次曲线拐点求解 |
| `intersect_curves` | Find intersection points of two Bezier curves | 递归细分求两条贝塞尔曲线交点 |

## CLI Usage / 命令行用法

```bash
python -m src.bezier_geom_2d --list-tools
python -m src.bezier_geom_2d --tool arc_length --args '{"points": [[0,0],[1,2],[3,2],[4,0]]}'
```

## Python API Example / Python 调用示例

```python
from src.bezier_geom_2d import handle_tool

res = handle_tool("tight_bbox", {"points": [[0, 0], [0, 4], [4, 4], [4, 0]]})
print(res["result"]["bbox"])
```

## License / 许可证

MIT License. Copyright (c) 2026 SuperAI Open-Source Community.
