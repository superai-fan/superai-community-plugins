# Mastermind Codebreaker & Knuth Minimax / 珠玑妙算规则裁判与最少步求解工坊

Pure Python 3.12 standard-library MCP plugin (`superai-mastermind-solver`) for Mastermind peg feedback scoring, candidate filtering, Knuth minimax and Shannon-entropy optimal next-guess selection, and automated game-play traces.

纯 Python 3.12 标准库实现的珠玑妙算（Mastermind）MCP 插件，支持黑白针精确反馈判定、可行候选集合过滤、基于 Knuth 极小极大与信息熵的最优下一猜测推荐及完整自动求解回放。

## Tools / 工具列表

- `score_guess`: Evaluate a guess against a secret code returning `blacks` (exact position & symbol), `whites` (correct symbol, wrong position), and `solved`.
- `filter_candidates`: Narrow the full code space using a history of `{guess, blacks, whites}` clues, detecting contradictory feedback.
- `suggest_next_guess`: Compute the optimal next guess minimizing worst-case remaining pool (`minimax`) or maximizing Shannon entropy (`entropy`) with expected remaining count.
- `simulate_game`: Play a full automated game solving a given `secret` code step by step, returning turn trace and total guesses needed.

## CLI Usage / 命令行用法

```bash
python -m src.mastermind_solver --list-tools
python -m src.mastermind_solver --tool score_guess --args '{"secret": [0, 1, 2, 3], "guess": [0, 2, 4, 3]}'
python -m src.mastermind_solver --tool suggest_next_guess --args '{"history": [{"guess": [0, 0, 1, 1], "blacks": 1, "whites": 0}]}'
python -m src.mastermind_solver --tool simulate_game --args '{"secret": [3, 5, 1, 2], "strategy": "minimax"}'
```

## License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
