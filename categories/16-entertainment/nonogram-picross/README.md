# Nonogram / Picross Generator & Line Solver (`nonogram-picross`)

**数织逻辑画谜生成与求解工坊** — Zero-dependency pure Python 3.12 MCP plugin for generating Nonogram clues from binary art grids, solving puzzles via line constraint propagation and backtracking, verifying uniqueness, and exporting ASCII / zero-CDN SVG sheets.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `generate_nonogram_clues` | Extract row/column run-length clues from a binary grid and check solvability/uniqueness. | 从二值图形提取行列提示并校验可解性与唯一解。 |
| `solve_nonogram` | Solve a Nonogram puzzle from row and column clues, reporting line-logic steps and uniqueness. | 根据行列提示执行行推理与回溯求解并检查唯一解。 |
| `validate_nonogram_clues` | Audit clue dimensions, total filled-cell parity, and line feasibility bounds. | 校验提示尺寸、行列填格总数一致性与行容量可行性。 |
| `export_nonogram_svg` | Render a blank or solved Nonogram grid with clues as standalone zero-CDN SVG. | 导出带行列提示的零 CDN SVG 空白题面或答案图。 |

## CLI Usage / 命令行用法

```bash
python -m src.nonogram_picross --list-tools
python -m src.nonogram_picross --tool generate_nonogram_clues --args '{"rows": [".#.#.", "#####", "#####", ".###.", "..#.."]}'
python -m src.nonogram_picross --tool solve_nonogram --args '{"row_clues": [[1,1],[5],[5],[3],[1]], "col_clues": [[2],[4],[4],[4],[2]]}'
```

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
