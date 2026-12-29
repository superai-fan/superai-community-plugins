# Word Ladder & Anagram Puzzle Engine (`word-chain-ladder`)

**词梯最短路径与变位词谜题引擎** — Zero-dependency pure Python 3.12 MCP plugin for shortest BFS word-ladder solving, single- and multi-word anagram discovery, pangram/isogram/palindrome verification, and seeded daily puzzle pack generation.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `solve_word_ladder` | Find the shortest one-letter-change word ladder using BFS. | 使用 BFS 求解单字母变换的最短词梯路径。 |
| `find_anagrams` | Find exact single-word anagrams and optional two-word anagram pairs. | 查找精确变位词及可选的双词变位组合。 |
| `check_word_properties` | Verify pangram, perfect pangram, isogram, palindrome, and letter histogram. | 检查全字母句、无重复字母词、回文与字母分布。 |
| `generate_daily_pack` | Generate a deterministic daily puzzle pack (ladder + anagram + constraint). | 生成可复现的每日文字谜题包（词梯/变位/约束挑战）。 |

## CLI Usage / 命令行用法

```bash
python -m src.word_chain_ladder --list-tools
python -m src.word_chain_ladder --tool solve_word_ladder --args '{"start": "COLD", "goal": "WARM"}'
python -m src.word_chain_ladder --tool check_word_properties --args '{"text": "The quick brown fox jumps over the lazy dog"}'
```

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
