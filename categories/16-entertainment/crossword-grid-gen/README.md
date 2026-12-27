# Crossword & Word-Search Grid Studio (`crossword-grid-gen`)

**纵横字谜与寻词网格工坊** — Zero-dependency pure Python 3.12 MCP plugin for generating intersection-scored crossword puzzles, directional word-search grids, symmetry/connectivity checks, and printable zero-CDN HTML/ASCII exports.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `generate_crossword` | Place word/clue pairs into a compact crossword grid with intersection scoring and numbered clues. | 根据词条与提示生成高交叉度纵横字谜与横纵编号提示。 |
| `generate_word_search` | Place words across configurable directions into a seeded word-search grid with answer coordinates. | 生成多方向寻词网格并输出答案起止坐标。 |
| `audit_crossword_grid` | Check rotational symmetry, white-cell connectivity, isolated words, and grid density. | 校验填字网格对称性、白格连通性、孤立词条与密度指标。 |
| `export_puzzle_html` | Export a crossword or word-search puzzle as standalone zero-CDN printable HTML. | 导出零外部 CDN、可打印的 HTML 纵横字谜或寻词题面。 |

## CLI Usage / 命令行用法

```bash
python -m src.crossword_grid_gen --list-tools
python -m src.crossword_grid_gen --tool generate_crossword --args '{"entries": [{"word": "PYTHON", "clue": "Popular scripting language"}, {"word": "THEORY", "clue": "Structured explanation"}, {"word": "NODE", "clue": "Graph vertex"}, {"word": "ORBIT", "clue": "Curved path around a star"}]}'
python -m src.crossword_grid_gen --tool generate_word_search --args '{"words": ["STAR", "MOON", "COMET", "ORBIT"], "size": 10, "seed": 42}'
```

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
