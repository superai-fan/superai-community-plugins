# Isometric Grid & Dungeon Room SVG Craft / 等轴测网格与像素房间纯 SVG 绘制工坊

Pure Python 3.12 standard-library MCP plugin (`superai-maze-iso-svg`) for procedural 2.5D isometric dungeon room heightmaps, BFS walkability verification, and crisp painter-ordered zero-CDN SVG/HTML scene rendering with five color palettes.

纯 Python 3.12 标准库实现的 2.5D 等轴测地牢房间与网格绘制 MCP 插件，支持可复现高度图生成、BFS 可行走连通性检测、五套明暗三面体配色方案以及零外部 CDN 的 SVG/HTML 导出。

## Tools / 工具列表

- `generate_iso_room`: Create a deterministic room heightmap (`0`=pit, `1`=floor, `2`=dais/step, `3`=wall/pillar) with perimeter walls, doorways, and optional props.
- `render_iso_svg`: Render any integer heightmap matrix into painter-ordered isometric cubes with top/left/right shading faces in standalone zero-CDN SVG (`xmlns="http://www.w3.org/2000/svg"`).
- `compute_iso_metrics`: Check walkable connectivity, tile elevation histogram, wall density, and bounding SVG dimensions for a room heightmap.
- `export_iso_html`: Wrap an isometric room SVG inside a standalone zero-CDN HTML preview card with biome palette legend and metrics.

## CLI Usage / 命令行用法

```bash
python -m src.maze_iso_svg --list-tools
python -m src.maze_iso_svg --tool generate_iso_room --args '{"width": 8, "depth": 8, "theme": "dungeon", "seed": 42}'
python -m src.maze_iso_svg --tool render_iso_svg --args '{"heights": [[3,3,3,3],[3,1,2,3],[3,1,1,3],[3,1,1,3]], "theme": "temple"}'
python -m src.maze_iso_svg --tool export_iso_html --args '{"width": 7, "depth": 7, "theme": "meadow", "seed": 12}'
```

## License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
