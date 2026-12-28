# Procedural Maze & Dungeon Map Forge (`maze-dungeon-gen`)

**程序化迷宫与地牢地图工坊** — Zero-dependency pure Python 3.12 MCP plugin for seeded maze generation (recursive backtracker & randomized Prim), BSP dungeon room-corridor carving, BFS shortest-path solving, and ASCII / zero-CDN SVG rendering.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `generate_maze` | Generate a seeded recursive-backtracker or Prim maze with solution path and ASCII map. | 生成可复现的回溯/Prim 迷宫，附带最短路径与 ASCII 地图。 |
| `generate_dungeon` | Carve a BSP room-and-corridor dungeon map with start/exit spawns and connectivity check. | 基于 BSP 二叉空间分割生成房间走廊地牢与起终点。 |
| `solve_grid_path` | Find the shortest BFS path on any ASCII map grid between start and goal coordinates. | 对任意字符网格执行 BFS 最短路径求解并返回轨迹。 |
| `export_map_svg` | Render a maze or dungeon map (with optional solution overlay) as standalone zero-CDN SVG. | 将迷宫或地牢（含可选路径高亮）导出为零 CDN SVG。 |

## CLI Usage / 命令行用法

```bash
python -m src.maze_dungeon_gen --list-tools
python -m src.maze_dungeon_gen --tool generate_maze --args '{"width": 15, "height": 11, "algorithm": "backtracker", "seed": 42}'
python -m src.maze_dungeon_gen --tool generate_dungeon --args '{"width": 32, "height": 20, "depth": 3, "seed": 7}'
```

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
