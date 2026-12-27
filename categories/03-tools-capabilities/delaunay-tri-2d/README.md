# Delaunay Triangulation 2D / 二维 Delaunay 三角剖分

Pure-Python Bowyer-Watson 2D Delaunay triangulation toolkit for computational geometry, mesh quality assessment, Voronoi-dual circumcenters, point location, and SVG-ready export.

纯 Python 实现的 Bowyer-Watson 二维 Delaunay 三角剖分工具箱，支持外接圆计算、网格质量评估、邻接边提取、点所在三角形定位以及 SVG 坐标导出。

## Features / 核心功能

- **Triangulation (`triangulate`)**: Bowyer-Watson incremental Delaunay triangulation with duplicate/collinear handling, returning indexed triangles, coordinates, unique edges, and boundary hull edges.
- **Circumcircles (`circumcircles`)**: Exact circumcenter, circumradius, and in-circle verification checking the empty-circumcircle Delaunay property across all triangles.
- **Mesh Quality (`mesh_quality`)**: Area, perimeter, min/max angle, aspect ratio, radius ratio, skewness summary, and worst-triangle ranking.
- **Locate Point (`locate_point`)**: Barycentric coordinate lookup finding the enclosing triangle (interior, edge, vertex, or outside) for query points.
- **SVG Mesh Data (`export_svg_mesh`)**: Normalized viewport coordinates, triangle polygon point strings, edge segments, and optional circumcircle overlays (no script elements).

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `triangulate` | Run Bowyer-Watson 2D Delaunay triangulation | 执行 Bowyer-Watson 二维 Delaunay 三角剖分 |
| `circumcircles` | Compute circumcenters, radii, and empty-circle check | 计算外接圆圆心、半径并验证空外接圆性质 |
| `mesh_quality` | Compute angle, aspect-ratio, and area mesh statistics | 计算角度、长宽比与面积等网格质量统计 |
| `locate_point` | Find enclosing triangle via barycentric coordinates | 通过重心坐标定位查询点所在的三角形 |
| `export_svg_mesh` | Emit SVG-ready mesh coordinates and polygon paths | 输出可用于 SVG 渲染的网格坐标与多边形路径 |

## CLI Usage / 命令行用法

```bash
python -m src.delaunay_tri_2d --list-tools
python -m src.delaunay_tri_2d --tool triangulate --args '{"points": [[0,0],[4,0],[4,4],[0,4],[2,2]]}'
```

## Python API Example / Python 调用示例

```python
from src.delaunay_tri_2d import handle_tool

res = handle_tool("triangulate", {"points": [[0, 0], [4, 0], [4, 4], [0, 4], [2, 2]]})
print(res["result"]["triangle_count"])  # 4
```

## License / 许可证

MIT License. Copyright (c) 2026 SuperAI Open-Source Community.
