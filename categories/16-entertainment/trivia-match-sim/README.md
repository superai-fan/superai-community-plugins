# Bracket & Quiz Difficulty Curve Modeler / 答题闯关难度曲线与通关率模拟器

Pure Python 3.12 standard-library MCP plugin (`superai-trivia-match-sim`) for game designers and quiz hosts: exact multi-round survival curves, seeded Monte Carlo contestant simulations (with lives, streaks, and lifelines), difficulty-curve tuning to target completion rates, and lifeline uplift analysis.

纯 Python 3.12 标准库实现的答题闯关与竞赛数值平衡 MCP 插件，支持逐轮存活率精确计算、含生命值/连击加分/锦囊道具的蒙特卡洛模拟、面向目标通关率的难度曲线反推及道具影响对比。

## Tools / 工具列表

- `model_survival_curve`: Compute exact per-round survival probabilities, cumulative elimination shares, expected prize with safe-haven checkpoints, and fairness flags.
- `simulate_tournament`: Run a seeded Monte Carlo simulation of quiz players across rounds with optional extra lives, streak multipliers, and skip/50-50 lifelines.
- `tune_difficulty_curve`: Solve for a smooth monotonic per-round pass-probability ladder (linear, exponential, or s-curve) matching a target final completion rate.
- `compare_lifeline_impact`: Compare baseline survival and expected score against `fifty_fifty`, `extra_life`, `skip_round`, and combined lifeline packages.

## CLI Usage / 命令行用法

```bash
python -m src.trivia_match_sim --list-tools
python -m src.trivia_match_sim --tool model_survival_curve --args '{"pass_probs": [0.95, 0.88, 0.8, 0.7, 0.6]}'
python -m src.trivia_match_sim --tool simulate_tournament --args '{"pass_probs": [0.9, 0.85, 0.75, 0.65], "players": 1000, "seed": 42}'
python -m src.trivia_match_sim --tool tune_difficulty_curve --args '{"rounds": 8, "target_clear_rate": 0.15}'
```

## License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
