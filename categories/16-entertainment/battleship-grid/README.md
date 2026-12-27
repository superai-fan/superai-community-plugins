# Battleship Fleet Placement & Heat-Map Lab / 海战棋布阵校验与概率热力推理工坊

Pure Python 3.12 standard-library MCP plugin (`superai-battleship-grid`) for validating 10×10 Battleship fleet layouts, adjudicating shot logs (`hit`, `miss`, `sunk`), computing optimal probability-density targeting heatmaps, and rendering standalone zero-CDN SVG grids.

纯 Python 3.12 标准库实现的 10×10 海战棋布阵校验与概率推理 MCP 插件，支持舰队合法性检查、炮击日志裁决、基于剩余船长的目标热力图求解以及零 CDN SVG 渲染。

## Tools / 工具列表

- `validate_fleet`: Validate ship bounds, lengths, standard fleet composition (`5, 4, 3, 3, 2`), overlaps, and optional no-adjacent-touching rule.
- `resolve_shots`: Replay a sequence of shots (e.g. `A1`, `C5`) against a valid fleet, tracking hits, misses, sunk ships, accuracy, and game-over state.
- `compute_heatmap`: Compute exact placement-density probability heatmap over remaining unsunk ships given `hits`, `misses`, and optional `sunk_cells`, recommending top target coordinates.
- `render_heatmap_svg`: Output a standalone zero-CDN SVG (`xmlns="http://www.w3.org/2000/svg"`) visualizing hits, misses, and targeting probability intensity.

## CLI Usage / 命令行用法

```bash
python -m src.battleship_grid --list-tools
python -m src.battleship_grid --tool compute_heatmap --args '{"hits": ["E5", "E6"], "misses": ["D5", "E4"]}'
python -m src.battleship_grid --tool render_heatmap_svg --args '{"hits": ["E5", "E6"], "misses": ["D5", "E4"]}'
```

## License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
