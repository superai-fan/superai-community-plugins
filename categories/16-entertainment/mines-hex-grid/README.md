# Hexagonal Grid Coordinates & Pathfinding Lab (`mines-hex-grid`)

**六边形战棋网格坐标与寻路工坊** — Zero-dependency pure Python 3.12 MCP plugin for axial/cube/offset hex-grid math, ring/spiral queries, line-of-sight tracing, terrain-weighted A* pathfinding, and standalone zero-CDN SVG hex maps.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `hex_geometry_query` | Convert axial/cube/offset coordinates, compute distance, rings, or filled spirals. | 执行轴/立方/偏移坐标互转，以及距离、环形与螺旋领域查询。 |
| `hex_line_of_sight` | Trace cube-lerped hex lines between two tiles and report obstacle blocking. | 计算两六边形间的直线轨迹并判断障碍物是否遮挡视线。 |
| `hex_astar_path` | Find minimum-cost A* path across a hex map with terrain weights and walls. | 在带地形代价与阻挡的六边形地图上执行 A* 最短路径求解。 |
| `export_hex_svg` | Render a pointy-top hex map with terrain fills, obstacles, and optional path overlay as zero-CDN SVG. | 导出带地形配色、阻挡与路径高亮的零 CDN SVG 六边形地图。 |

## CLI Usage / 命令行用法

```bash
python -m src.mines_hex_grid --list-tools
python -m src.mines_hex_grid --tool hex_geometry_query --args '{"op": "spiral", "center": [0, 0], "radius": 2}'
python -m src.mines_hex_grid --tool hex_astar_path --args '{"radius": 2, "start": [-2, 0], "goal": [2, 0], "obstacles": [[0, 0]]}'
```

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
