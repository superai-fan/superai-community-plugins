# Bilingual & Diagonal Word-Search Forge / 多方向寻词网格与教学字谜工坊

Pure Python 3.12 standard-library MCP plugin (`superai-word-search-multi`) for generating reproducible 8-direction English and CJK word-search grids, verifying and solving puzzles, and exporting zero-CDN printable HTML/SVG sheets.

纯 Python 3.12 标准库实现的多方向（横/竖/斜/反向）中英文寻词网格生成器与求解器，支持可复现随机种子、交叉重叠率统计及零外部 CDN 的 HTML/SVG 导出。

## Tools / 工具列表

- `generate_word_search`: Place English or CJK words in 2, 4, or 8 directions on a sized grid with letter-overlap optimization, answer-key coordinates, and filler noise matched to script.
- `solve_word_search`: Search any existing character grid for a list of target words across allowed directions, reporting found coordinates or missing words.
- `verify_puzzle`: Audit a generated or custom word-search grid for accidental duplicate occurrences, coverage ratio, direction balance, and overlap density.
- `render_puzzle`: Export a standalone zero-CDN SVG and printable HTML puzzle page with optional answer-key highlight overlay.

## CLI Usage / 命令行用法

```bash
python -m src.word_search_multi --list-tools
python -m src.word_search_multi --tool generate_word_search --args '{"words": ["PYTHON", "PUZZLE", "GRID", "SEARCH"], "size": 10, "seed": 42}'
python -m src.word_search_multi --tool generate_word_search --args '{"words": ["星辰大海", "春暖花开", "山水画"], "size": 7, "seed": 9}'
python -m src.word_search_multi --tool render_puzzle --args '{"words": ["LOGIC", "CHESS", "MUSIC"], "size": 8, "show_answers": true}'
```

## License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
