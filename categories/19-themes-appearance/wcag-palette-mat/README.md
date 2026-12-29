# Full-Matrix WCAG & APCA Contrast Grid (`superai-wcag-palette-mat`)

Pure Python 3.12 stdlib N×N foreground/background WCAG 2.1 and APCA-style `Lc` contrast matrix builder and zero-CDN HTML swatch exporter.

纯 Python 3.12 标准库实现的全矩阵 WCAG 2.1 与 APCA 风格 `Lc` 对比度计算器与零外链 HTML 色卡生成器。

## Features / 核心功能

- **Dual Contrast Models / 双标准对比度**: Evaluates both WCAG 2.1 ratio (`AAA` ≥ 7.0, `AA` ≥ 4.5, `AA_LARGE` ≥ 3.0) and signed APCA-style `Lc` lightness contrast (dark-on-light positive, light-on-dark negative).
- **N×N Palette Matrix / 全矩阵审计**: Tests every ordered `(foreground, background)` pair and surfaces passing combinations.
- **Zero-CDN HTML Swatch Grid / 零外链 HTML 色卡**: Renders crisp standalone contrast cards with live `Aa` samples and pass badges.
- **Markdown Table Export / Markdown 导出**: Produces compact tables ready for design reviews and accessibility sign-offs.

## Tools / MCP 工具

| Tool | Description |
| --- | --- |
| `compute_pair_contrast` | Compute WCAG 2.1 ratio, grade, and APCA-style `Lc` value for a foreground/background pair. |
| `build_contrast_matrix` | Compute the full N×N contrast matrix for a named palette dict with passing pair summaries. |
| `render_swatch_html` | Render a self-contained zero-CDN HTML swatch matrix showing live previews and grades. |
| `render_matrix_markdown` | Export the contrast matrix and best AA/AAA pairings as a Markdown table. |

## CLI Usage / 命令行用法

```bash
python -m src.wcag_palette_mat --list-tools

python -m src.wcag_palette_mat --tool compute_pair_contrast --args '{"foreground": "#0f172a", "background": "#f8fafc"}'

python -m src.wcag_palette_mat --tool build_contrast_matrix --args '{"palette": {"ink": "#0f172a", "paper": "#f8fafc", "brand": "#2563eb"}}'
```

## License / 许可

MIT — Copyright (c) 2026 SuperAI Open-Source Community.
