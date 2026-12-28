# Solvable Minesweeper Board & Logic Solver (`minesweep-logic`)

**无猜扫雷棋盘生成与逻辑推理工坊** — Zero-dependency pure Python 3.12 MCP plugin for generating seeded Minesweeper boards with guaranteed safe openings, running single-cell + pairwise subset constraint deduction (zero guessing), checking full solvability, and exporting ASCII / zero-CDN SVG snapshots.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `generate_minesweeper_board` | Generate a seeded Minesweeper board (optionally enforcing no-guess solvability). | 生成首击安全且可选无猜可解的扫雷棋盘。 |
| `deduce_minesweeper_moves` | Deduce guaranteed safe cells and guaranteed mines from a visible board state. | 基于当前可见数字棋盘推理必安全格与必雷格。 |
| `solve_minesweeper_logic` | Simulate full no-guess logical solving from a safe opening coordinate. | 从安全起点模拟完整无猜推理并返回步骤轨迹。 |
| `export_minesweeper_svg` | Render a Minesweeper visible or revealed board as standalone zero-CDN SVG. | 导出零外部 CDN 的 SVG 扫雷局面或全解快照。 |

## CLI Usage / 命令行用法

```bash
python -m src.minesweep_logic --list-tools
python -m src.minesweep_logic --tool generate_minesweeper_board --args '{"width": 8, "height": 8, "mines": 10, "require_solvable": true, "seed": 42}'
python -m src.minesweep_logic --tool deduce_minesweeper_moves --args '{"rows": ["11.", "?.?", "..."]}'
```

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
