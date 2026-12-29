# Voronoi Partition SVG Forge / 泰森多边形 Voronoi 分区 SVG 生成器

Pure-Python 3.12 stdlib bounded 2D Voronoi partition generator with exact half-plane clipping, Lloyd relaxation, and accessible SVG rendering.
纯 Python 3.12 标准库二维有界 Voronoi 分区与 Lloyd 松弛 SVG 生成插件，零外部依赖、零网络调用。

- Homepage: <https://superai.fan/plugins/svg-voronoi-lite>
- License: MIT

## Features / 核心功能

- **Exact Half-Plane Voronoi Clipping**: Clips each site's cell against perpendicular bisectors of all other sites inside a bounded canvas.
  **精确半平面裁剪**：对任意站点集合计算矩形边界内的精确 Voronoi 多边形。
- **Lloyd Centroidal Relaxation**: Iteratively moves sites toward polygon centroids and tracks uniformity coefficient of variation.
  **Lloyd 质心松弛**：迭代优化站点分布并评估面积均匀性。
- **Nearest-Site Query & SVG Output**: Answers nearest-site queries with margin-to-second-best and renders dark/light accessible SVGs.
  **最近站点查询与 SVG**：输出最近邻与次近邻间距并生成明暗主题 SVG。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `compute_voronoi_cells` | Compute bounded Voronoi cell polygons, areas, and shares. |
| `find_nearest_site` | Query nearest Voronoi site(s) and margin for test points. |
| `relax_lloyd_step` | Run Lloyd centroidal relaxation iterations to equalize cell areas. |
| `compute_partition_stats` | Report cell area stats, uniformity score, and closest site pair. |
| `render_voronoi_svg` | Render an accessible dark/light Voronoi partition diagram SVG. |

## CLI Usage / 命令行用法

```bash
python -m src.svg_voronoi_lite --list-tools
python -m src.svg_voronoi_lite --tool compute_partition_stats --args '{"sites":[{"id":"S1","x":100,"y":100},{"id":"S2","x":300,"y":200}],"width":400,"height":300}'
```

## Python API Example / Python 调用示例

```python
from src.svg_voronoi_lite import handle_tool

out = handle_tool("render_voronoi_svg", {
    "sites": [{"id": "HubA", "x": 120, "y": 90}, {"id": "HubB", "x": 380, "y": 140}, {"id": "HubC", "x": 240, "y": 280}],
    "width": 500,
    "height": 360,
    "title": "Coverage Zones",
})
print(out["ok"], out["result"]["cell_count"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
