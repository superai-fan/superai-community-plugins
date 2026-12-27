# Go / Weiqi 9×9 Territory & Liberty Engine / 围棋九路盘气数提子与目数计算引擎

Pure Python 3.12 standard-library MCP plugin (`superai-board-go-scoring`) for 9×9 Go (Weiqi/Baduk) group liberty analysis, atari detection, capture/suicide/simple-ko move adjudication, Chinese area and Japanese territory scoring, and zero-CDN ASCII/SVG rendering.

纯 Python 3.12 标准库实现的 9×9 围棋九路盘 MCP 插件，支持棋块气数与打吃识别、落子提子/禁入点/打劫裁决、中国数子法与日本数目法终局计分及零 CDN ASCII/SVG 棋盘渲染。

## Tools / 工具列表

- `analyze_position`: Partition all stones into connected groups, compute exact liberty counts and coordinates, flag groups in atari (1 liberty) or zero-liberty illegal states.
- `play_moves`: Replay algebraic moves (e.g. `E5`, `D5`, `pass`; columns `A–J` skipping `I`) enforcing occupancy, capture-before-suicide, suicide ban, and simple-ko rules.
- `score_board`: Compute flood-fill territory ownership, neutral dame points, Chinese area score (`stones + territory + komi`), and Japanese territory score (`territory + captures + komi`).
- `render_board`: Output an ASCII 9×9 Go board with star points and standalone zero-CDN SVG (`xmlns="http://www.w3.org/2000/svg"`).

## CLI Usage / 命令行用法

```bash
python -m src.board_go_scoring --list-tools
python -m src.board_go_scoring --tool play_moves --args '{"moves": ["E5", "E6", "D5", "F5", "E4"]}'
python -m src.board_go_scoring --tool score_board --args '{"rows": ["BBBB.WWWW", "BBBB.WWWW", "BBBB.WWWW", "BBBB.WWWW", "BBBB.WWWW", "BBBB.WWWW", "BBBB.WWWW", "BBBB.WWWW", "BBBB.WWWW"], "komi": 5.5}'
python -m src.board_go_scoring --tool render_board --args '{"moves": ["E5", "C3", "G7"]}'
```

## License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
