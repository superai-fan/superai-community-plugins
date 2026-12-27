# Connect-Four Board Referee & AI Solver / 四子棋规则裁判与极小极大搜索工坊

Pure Python 3.12 standard-library MCP plugin (`superai-connect4-minimax`) for validating 6x7 Connect-Four positions, analyzing tactical threats and forks, computing depth-bounded alpha-beta minimax recommendations, and rendering clean ASCII/SVG boards with zero external CDNs.

纯 Python 3.12 标准库实现的四子棋（Connect-Four）MCP 插件，支持 6×7 棋局合法性校验、杀招与双响炮威胁检测、Alpha-Beta 剪枝搜索求解及零外部 CDN 的 ASCII/SVG 棋盘渲染。

## Tools / 工具列表

- `validate_board`: Parse a board grid (`rows`) or move sequence (`moves`, 1-based or 0-based columns), enforce gravity/turn-parity rules, detect winners and winning coordinates.
- `analyze_threats`: Identify immediate winning drops, forced blocks, double-threat forks, unsafe drops giving the opponent a win directly above, and odd/even parity threat rows.
- `solve_best_move`: Run alpha-beta minimax search (depth 1–7, center-first ordering, transposition cache) to score every legal column and return the best move and principal variation.
- `render_board`: Output a crisp ASCII board and standalone zero-CDN SVG (`xmlns="http://www.w3.org/2000/svg"`) highlighting winning lines or suggested columns.

## CLI Usage / 命令行用法

```bash
python -m src.connect4_minimax --list-tools
python -m src.connect4_minimax --tool validate_board --args '{"moves": [3, 3, 4, 4, 5, 5, 6]}'
python -m src.connect4_minimax --tool analyze_threats --args '{"moves": [3, 2, 3, 2, 3]}'
python -m src.connect4_minimax --tool solve_best_move --args '{"moves": [3, 2, 3, 2], "depth": 4}'
python -m src.connect4_minimax --tool render_board --args '{"moves": [3, 3, 4, 2], "format": "both"}'
```

## License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
