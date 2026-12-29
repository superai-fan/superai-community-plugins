# Generalized N×N K-in-a-Row & Gravity Lab / 广义井字棋与连子棋规则求解工坊

Pure Python 3.12 standard-library MCP plugin (`superai-tic-tac-toe-nxn`) for generalized `N×N` `K`-in-a-row boards supporting standard, Misere (avoid making K-in-a-row), and optional column-gravity modes, plus win/fork detection, optimal 3×3 minimax solving, and zero-CDN ASCII/SVG rendering.

纯 Python 3.12 标准库实现的广义 N×N K 连子井字棋 MCP 插件，支持标准、Misere（连成者负）与重力落子规则，提供合法性校验、双杀分叉检测、3×3 最优求解及零 CDN ASCII/SVG 棋盘输出。

## Tools / 工具列表

- `validate_board`: Check board dimensions, turn parity, gravity constraints, winner (standard or Misere), draw status, and winning coordinates.
- `analyze_threats`: Identify immediate winning (or losing in Misere) moves, forced blocks, double-threat forks, and safe moves.
- `solve_best_move`: Exact memoized minimax solver for 3×3 (standard and Misere) and depth-bounded alpha-beta heuristic advisor for 4×4–7×7 boards.
- `render_board`: Output clean ASCII grid and standalone zero-CDN SVG (`xmlns="http://www.w3.org/2000/svg"`) highlighting winning lines and recommended cells.

## CLI Usage / 命令行用法

```bash
python -m src.tic_tac_toe_nxn --list-tools
python -m src.tic_tac_toe_nxn --tool validate_board --args '{"rows": ["XX.", "OO.", "..."], "k": 3}'
python -m src.tic_tac_toe_nxn --tool solve_best_move --args '{"rows": ["X..", ".O.", "..."], "k": 3, "misere": false}'
python -m src.tic_tac_toe_nxn --tool render_board --args '{"rows": ["X.O", ".X.", "O.X"], "k": 3}'
```

## License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
