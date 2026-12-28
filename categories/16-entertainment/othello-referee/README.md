# Reversi / Othello Rules & Mobility Engine / 黑白棋规则裁判与行动力评估引擎

Pure Python 3.12 standard-library MCP plugin (`superai-othello-referee`) for 8x8 Othello (Reversi) legal-move analysis, move sequence adjudication with automatic pass handling, corner/mobility positional evaluation, and zero-CDN ASCII/SVG rendering.

纯 Python 3.12 标准库实现的 8×8 黑白棋（Reversi / Othello）裁判与行动力分析 MCP 插件，支持合法落子与翻子计算、自动停手与终局判定、角位/星位/行动力评估及零 CDN ASCII/SVG 棋盘输出。

## Tools / 工具列表

- `legal_moves`: Enumerate all legal moves (coordinates + algebraic `d3` notation) for the active player, reporting flipped discs count and coordinates per move, plus pass/game-over state.
- `apply_moves`: Replay a move sequence from the standard starting position (or custom board), rejecting illegal drops, auto-handling forced passes, and reporting final disc counts and winner.
- `evaluate_position`: Score any board using classic Othello heuristics — corner control, C/X-square danger, edge parity, disc mobility delta, frontier discs, and positional weight matrix — plus best recommended move (optional 1- or 2-ply lookahead).
- `render_board`: Render an 8x8 Othello position as crisp ASCII (marking legal moves with `*`) and standalone zero-CDN SVG (`xmlns="http://www.w3.org/2000/svg"`).

## CLI Usage / 命令行用法

```bash
python -m src.othello_referee --list-tools
python -m src.othello_referee --tool legal_moves --args '{"player": "B"}'
python -m src.othello_referee --tool apply_moves --args '{"moves": ["d3", "c3", "c4", "c5"]}'
python -m src.othello_referee --tool evaluate_position --args '{"moves": ["d3", "c3", "c4"], "depth": 2}'
python -m src.othello_referee --tool render_board --args '{"moves": ["d3", "c3"], "show_legal": true}'
```

## License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
