# Convex Hull 2D / 二维凸包几何工具

Offline pure-Python 2D computational geometry toolkit implementing Andrew's monotone chain convex hull, shoelace polygon metrics, raycast point-in-polygon testing, rotating-calipers diameter, and divide-and-conquer closest pair.

离线纯 Python 二维计算几何工具箱，提供 Andrew 单调链凸包、鞋带公式多边形度量、射线法点在多边形内检测、旋转卡壳直径及分治法最近点对求解。

## Features / 核心功能

- **Convex Hull (`convex_hull`)**: Andrew's monotone chain returning CCW vertices, perimeter, area, interior/boundary counts, and optional collinear boundary retention.
- **Polygon Metrics (`polygon_metrics`)**: Signed/absolute shoelace area, perimeter, centroid, orientation (CCW/CW/degenerate), convexity check, and simple-polygon self-intersection detection.
- **Point in Polygon (`point_in_polygon`)**: Ray-casting test with exact segment-boundary tolerance for single or batch query points (`inside`, `boundary`, `outside`).
- **Hull Diameter (`hull_diameter`)**: Rotating calipers farthest-pair diameter, axis-aligned bounding box (AABB), aspect ratio, and minimum-width sweep across hull edges.
- **Closest Pair (`closest_pair`)**: Divide-and-conquer O(n log n) closest pair of distinct 2D points with duplicate detection and distance summary.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `convex_hull` | Compute 2D convex hull via Andrew's monotone chain | 使用 Andrew 单调链计算二维凸包 |
| `polygon_metrics` | Area, perimeter, centroid, orientation, convexity, self-intersection | 计算多边形面积、周长、质心、方向、凸性与自交检测 |
| `point_in_polygon` | Batch raycast point-in-polygon with boundary classification | 批量射线法判定点在多边形内部、边界或外部 |
| `hull_diameter` | Rotating-calipers diameter, farthest pair, and min hull width | 旋转卡壳求凸包直径、最远点对与最小宽度 |
| `closest_pair` | Divide-and-conquer closest pair among 2D points | 分治法求解二维点集最近点对 |

## CLI Usage / 命令行用法

```bash
python -m src.convex_hull_2d --list-tools
python -m src.convex_hull_2d --tool convex_hull --args '{"points": [[0,0],[2,0],[2,2],[0,2],[1,1]]}'
```

## Python API Example / Python 调用示例

```python
from src.convex_hull_2d import handle_tool

res = handle_tool(
    "convex_hull",
    {"points": [[0, 0], [4, 0], [4, 3], [0, 3], [2, 1]]},
)
print(res["result"]["area"])  # 12.0
```

## License / 许可证

MIT License. Copyright (c) 2026 SuperAI Open-Source Community.
