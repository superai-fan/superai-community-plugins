# Board & Chess Rules Referee (`board-chess-referee`)

**棋类对弈规则裁判引擎** — Zero-dependency pure Python 3.12 MCP plugin for chess (FEN/SAN/UCI) and 15x15 Gomoku rules adjudication, PGN annotation, threat detection, and board rendering.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `validate_chess_move` | Validate a UCI or SAN chess move against a FEN position and return updated state. | 基于 FEN 校验 UCI/SAN 国际象棋走法并返回新局面状态。 |
| `analyze_chess_position` | List legal moves, check/checkmate/stalemate status, material balance, and render board. | 分析局面合法走法、将军/将死/逼和状态、子力对比与棋盘渲染。 |
| `analyze_gomoku_board` | Detect Gomoku five-in-a-row wins, open/closed fours, open threes, and immediate threats. | 分析 15x15 五子棋胜负、活四/冲四/活三及关键威胁点。 |
| `annotate_pgn` | Replay, validate, and annotate a PGN game from move list with final board diagram. | 逐手回放并校验 PGN 棋谱，生成带标记批注与终局棋盘。 |

## CLI Usage / 命令行用法

```bash
python -m src.board_chess_referee --list-tools
python -m src.board_chess_referee --tool analyze_chess_position --args '{"fen": "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1", "unicode": true}'
python -m src.board_chess_referee --tool validate_chess_move --args '{"fen": "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1", "move": "e4"}'
python -m src.board_chess_referee --tool analyze_gomoku_board --args '{"moves": [["B", 7, 7], ["W", 7, 8], ["B", 7, 6], ["W", 8, 8], ["B", 7, 5]]}'
python -m src.board_chess_referee --tool annotate_pgn --args '{"pgn": "1. e4 e5 2. Qh5 Nc6 3. Bc4 Nf6 4. Qxf7#"}'
```

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
