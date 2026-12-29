# Countdown / Boggle Grid Word Finder Lab / 字母方阵连词游戏与词库评分工坊

Pure Python 3.12 standard-library MCP plugin (`superai-word-anagram-game`) for Boggle-style 4×4 letter-grid generation, prefix-pruned DFS word finding with exact tile paths, Scrabble/Boggle rarity scoring, and zero-CDN HTML/SVG board rendering.

纯 Python 3.12 标准库实现的 Boggle / Countdown 风格字母方阵连词游戏 MCP 插件，支持基于经典骰面的确定性 4×4 棋盘生成、前缀剪枝 DFS 路径求解、长度与稀有字母复合计分及零 CDN HTML/SVG 导出。

## Tools / 工具列表

- `generate_board`: Generate a seeded 4×4 letter board using classic Boggle 16-dice frequency distributions, reporting vowel ratio and ASCII layout.
- `solve_grid`: Use prefix-pruned 8-neighbor DFS over a 4×4 (or NxN) letter grid to discover valid words from a custom or built-in dictionary, returning exact path coordinates and scores.
- `score_words`: Score a player's submitted word list using Boggle length scoring or rare-letter weighted scoring, optionally validating each word against the grid.
- `render_board_html`: Export a standalone zero-CDN HTML page containing an inline SVG board with optional highlighted path for a chosen word.

## CLI Usage / 命令行用法

```bash
python -m src.word_anagram_game --list-tools
python -m src.word_anagram_game --tool generate_board --args '{"seed": 42}'
python -m src.word_anagram_game --tool solve_grid --args '{"rows": ["CATS", "OREN", "PALE", "DISH"]}'
python -m src.word_anagram_game --tool render_board_html --args '{"rows": ["CATS", "OREN", "PALE", "DISH"], "highlight_word": "CATS"}'
```

## License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
