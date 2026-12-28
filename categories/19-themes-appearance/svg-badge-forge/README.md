# Shield-Style Status Badge SVG Generator (`superai-svg-badge-forge`)

Pure Python 3.12 stdlib generator for crisp shield-style SVG status badges with bilingual Latin/CJK glyph-width estimation.

纯 Python 3.12 标准库实现的开源状态徽章纯 SVG 生成工坊。

## Styles / 支持风格

- `flat` — Classic 3px rounded shield badge with subtle vertical sheen.
- `flat-square` — Sharp 0px corners with flat color blocks.
- `plastic` — Glossy highlight gradient with 4px rounded corners.

## Tools / MCP 工具

| Tool | Description |
| --- | --- |
| `generate_badge_svg` | Render a standalone accessible SVG status badge with automatic WCAG contrast ink selection. |
| `generate_badge_strip` | Generate a batch of named status badges plus combined HTML strip preview. |
| `estimate_text_width` | Measure approximate rendered width in px for Latin, CJK, and mixed bilingual badge strings. |
| `list_color_aliases` | Return semantic color alias hex codes (`success`, `info`, `warning`, `danger`, etc.). |

## CLI Usage / 命令行用法

```bash
python -m src.svg_badge_forge --list-tools

python -m src.svg_badge_forge --tool generate_badge_svg --args '{"label": "build", "message": "passing", "color": "success", "style": "flat"}'
```

## License / 许可

MIT — Copyright (c) 2026 SuperAI Open-Source Community.
