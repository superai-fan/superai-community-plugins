# Cryptogram & Quote Puzzle Generator Lab (`cipher-cross-clue`)

**名言密码替换谜题与渐进提示工坊** — Zero-dependency pure Python 3.12 MCP plugin for creating strict derangement (no letter maps to itself) quote cryptograms, computing frequency & word-pattern hints, tracking progressive solver guesses, and exporting standalone zero-CDN printable HTML worksheets.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `generate_cryptogram` | Encode a quote using a seeded derangement cipher (zero fixed-point letters) plus starter hints. | 生成严格无不动点的随机单表替换名言谜题与初始提示。 |
| `analyze_word_patterns` | Compute cipher frequency counts, canonical word patterns (e.g. `1231`), and single-letter clues. | 统计密文字母频次、标准词形模式与单词结构线索。 |
| `apply_cryptogram_guesses` | Apply partial user letter substitutions, flag collisions, and compute solved completion %. | 代入部分猜测映射、检测冲突并计算解题完成度。 |
| `export_cryptogram_html` | Render a printable zero-CDN HTML cryptogram worksheet with blank write-in slots. | 导出零外部 CDN、可打印填空的 HTML 密码谜题练习纸。 |

## CLI Usage / 命令行用法

```bash
python -m src.cipher_cross_clue --list-tools
python -m src.cipher_cross_clue --tool generate_cryptogram --args '{"quote": "Curiosity lights the quiet path.", "author": "Unknown", "seed": 42, "reveal_count": 2}'
```

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
