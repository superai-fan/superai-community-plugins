# Typography Scale & Font Pairing Advisor (`superai-font-pair-advisor`)

Pure Python 3.12 stdlib typography system designer for bilingual CJK + Latin interfaces and documents.

纯 Python 3.12 标准库实现的中英文双语字体搭配、模块化字阶与阅读节奏顾问。

## Features / 核心功能

- **CJK + Latin Font Stacks / 双语字体栈**: Curated system-safe pairings for `modern_saas`, `editorial`, `technical_docs`, `minimal_mono`, `warm_literary`, and `high_density_ui`.
- **Modular Type Scales / 模块化字阶**: Supports Minor Second through Golden Ratio (`1.067`–`1.618`) with `px`, `rem`, paired `line-height`, `letter-spacing`, and optional fluid `clamp(...)`.
- **Readability Scorer / 阅读节奏评分**: Estimates characters per line (CPL) for Latin, CJK, and mixed scripts, scores vertical leading, and recommends adjustments.
- **CSS Variable Export / CSS 变量导出**: Generates `:root` custom properties and base heading/prose rules with zero external font CDNs.

## Tools / MCP 工具

| Tool | Description |
| --- | --- |
| `recommend_pairing` | Return curated CJK + Latin heading, body, and monospace font stacks for a design tone. |
| `generate_type_scale` | Compute a modular typography scale with `px`, `rem`, line-height, tracking, and optional `clamp(...)`. |
| `score_readability` | Evaluate line-height and CPL measure readability for Latin, CJK, or mixed bilingual text. |
| `export_typography_css` | Emit a ready-to-use `:root` CSS typography token stylesheet combining pairing and modular scale. |

## CLI Usage / 命令行用法

```bash
python -m src.font_pair_advisor --list-tools

python -m src.font_pair_advisor --tool recommend_pairing --args '{"tone": "technical_docs"}'

python -m src.font_pair_advisor --tool generate_type_scale --args '{"base_px": 16, "ratio": "perfect_fourth", "fluid": true}'

python -m src.font_pair_advisor --tool score_readability --args '{"font_size_px": 16, "line_height": 1.65, "container_width_px": 640, "script": "mixed"}'
```

## License / 许可

MIT — Copyright (c) 2026 SuperAI Open-Source Community.
