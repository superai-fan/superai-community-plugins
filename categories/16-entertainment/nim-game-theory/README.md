# Nim, Sprague-Grundy & Impartial Game Lab / 尼姆博弈与 SG 必胜策略数学工坊

Pure Python 3.12 standard-library MCP plugin (`superai-nim-game-theory`) for impartial combinatorial game theory: normal and Misere Nim XOR winning-move calculation, Sprague-Grundy (`mex`) tables for subtraction games, Kayles/splitting game analysis, and automated optimal-play simulation.

纯 Python 3.12 标准库实现的尼姆博弈与 Sprague-Grundy 数学工坊 MCP 插件，支持标准及 Misere 尼姆博弈异或求解、减法取子与分堆博弈 SG 函数计算及最优策略分步讲解。

## Tools / 工具列表

- `analyze_nim`: Compute binary representations, nim-sum XOR, P-position vs N-position status, and all winning moves for normal or Misere Nim.
- `compute_subtraction_grundy`: Compute Sprague-Grundy `g(n)` values via `mex` for any subtraction game (e.g. take `{1, 3, 4}`), detecting periodicity and optimal move sets on multi-heap states.
- `analyze_wythoff_or_takeaway`: Evaluate 2-heap Wythoff's game (cold positions using golden-ratio Beatty sequences) and suggest winning removals.
- `simulate_nim_match`: Run a complete optimal-vs-optimal (or optimal-vs-greedy) Nim match returning turn-by-turn nim-sum traces and explanations.

## CLI Usage / 命令行用法

```bash
python -m src.nim_game_theory --list-tools
python -m src.nim_game_theory --tool analyze_nim --args '{"heaps": [3, 4, 5], "misere": false}'
python -m src.nim_game_theory --tool compute_subtraction_grundy --args '{"max_n": 15, "allowed_moves": [1, 3, 4], "heaps": [7, 10]}'
python -m src.nim_game_theory --tool analyze_wythoff_or_takeaway --args '{"heap_a": 4, "heap_b": 7}'
```

## License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
