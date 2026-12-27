# Dijkstra & A* 2D Grid / 二维栅格 A* 与 Dijkstra 寻路

Pure-Python 2D grid pathfinding toolkit featuring A*, Dijkstra, and BFS across obstacle and weighted-terrain grids, selectable heuristics (Manhattan, Octile, Euclidean), Bresenham line-of-sight path smoothing, algorithm comparisons, and ASCII/SVG preview generation.

纯 Python 二维栅格寻路工具箱，支持障碍物与带权地形上的 A*、Dijkstra、BFS 搜索，提供曼哈顿/八方向/欧氏启发式、Bresenham 视线平滑、算法对比以及 ASCII/SVG 预览。

## Features / 核心功能

- **Find Path (`find_path`)**: Run `astar`, `dijkstra`, or `bfs` with 4-way or 8-way moves (optional corner-cutting guard), terrain weights, heuristic choice, and optional ASCII rendering.
- **Compare Algorithms (`compare_algorithms`)**: Benchmark expanded nodes, path length, and total cost across A*, Dijkstra, and BFS on the same grid.
- **Smooth Path (`smooth_path`)**: Shortcut redundant waypoints using integer Bresenham line-of-sight checks against obstacle cells.
- **Render Preview (`render_preview`)**: Generate compact ASCII map and script-free SVG grid overlay highlighting obstacles, start, goal, and path.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `find_path` | Run A*, Dijkstra, or BFS on a 2D weighted grid | 在二维带权栅格上执行 A*/Dijkstra/BFS 寻路 |
| `compare_algorithms` | Compare expanded nodes and cost across algorithms | 对比多种寻路算法的扩展节点与路径成本 |
| `smooth_path` | Simplify path via Bresenham line-of-sight checks | 使用视线检测对折线路径进行平滑简化 |
| `render_preview` | Render ASCII and SVG preview of grid and path | 生成栅格地图与路径的 ASCII/SVG 预览 |

## CLI Usage / 命令行用法

```bash
python -m src.dijkstra_astar_2d --list-tools
python -m src.dijkstra_astar_2d --tool find_path --args '{"grid":[[0,0,0],[0,1,0],[0,0,0]],"start":[0,0],"goal":[2,2]}'
```

## Python API Example / Python 调用示例

```python
from src.dijkstra_astar_2d import handle_tool

res = handle_tool("find_path", {"grid": [[0, 0, 0], [0, 1, 0], [0, 0, 0]], "start": [0, 0], "goal": [2, 2]})
print(res["result"]["cost"])  # 4.0
```

## License / 许可证

MIT License. Copyright (c) 2026 SuperAI Open-Source Community.
