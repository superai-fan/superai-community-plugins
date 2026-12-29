# Sokoban Puzzle Validator & BFS/A* Solver (`sokoban-level-lab`)

**推箱子关卡校验与最短步数求解工坊** — Zero-dependency pure Python 3.12 MCP plugin for validating Sokoban ASCII maps, detecting corner deadlocks, solving compact levels via A* with Manhattan heuristic and pruning, verifying move replays, and rendering zero-CDN SVG level diagrams.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `validate_sokoban_level` | Check player count, box/goal parity, and initial non-goal corner deadlocks. | 校验玩家唯一性、箱子/目标平衡与初始死角死锁。 |
| `solve_sokoban` | Find the shortest move sequence using A* with deadlock pruning (`u/d/l/r` walk, `U/D/L/R` push). | 使用带死锁剪枝的 A* 算法求解最短移动/推箱序列。 |
| `replay_sokoban_moves` | Replay a move string on a level and verify legality and solved completion. | 回放走法序列并校验每一步合法性与最终过关状态。 |
| `export_sokoban_svg` | Render a Sokoban ASCII level as standalone zero-CDN SVG. | 将推箱子关卡导出为零外部 CDN 的矢量 SVG 图。 |

## CLI Usage / 命令行用法

```bash
python -m src.sokoban_level_lab --list-tools
python -m src.sokoban_level_lab --tool solve_sokoban --args '{"rows": ["######", "#@ $.#", "######"]}'
```

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
