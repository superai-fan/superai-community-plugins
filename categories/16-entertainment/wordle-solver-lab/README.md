# Information-Theory Word Puzzle Solver (`wordle-solver-lab`)

**信息熵猜词游戏策略实验室** — Zero-dependency pure Python 3.12 MCP plugin for duplicate-aware G/Y/B feedback scoring, hard-mode candidate filtering, Shannon-entropy guess ranking, and solver benchmark simulation.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `score_word_guess` | Compute exact duplicate-aware G/Y/B feedback pattern for a guess against a target word. | 计算猜测词与目标词的精确绿/黄/灰反馈（支持重复字母）。 |
| `filter_candidates` | Filter candidate word lists using accumulated G/Y/B feedback with optional hard-mode rules. | 基于多轮反馈与可选困难模式约束过滤剩余候选词。 |
| `rank_entropy_guesses` | Rank guesses by Shannon entropy (bits of expected information gain) and partition stats. | 按香农信息熵增益与划分桶统计对候选猜测进行排序。 |
| `benchmark_word_solver` | Simulate entropy-guided solving over a word list and report average guesses and win rate. | 在词表上批量模拟求解过程并统计平均步数与胜率分布。 |

## CLI Usage / 命令行用法

```bash
python -m src.wordle_solver_lab --list-tools
python -m src.wordle_solver_lab --tool score_word_guess --args '{"guess": "SPEED", "target": "ABIDE"}'
python -m src.wordle_solver_lab --tool rank_entropy_guesses --args '{"candidates": ["CRANE", "SLATE", "TRACE", "ALERT", "STARE"]}'
```

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
