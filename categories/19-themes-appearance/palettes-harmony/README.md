# Color Wheel Harmony & Accent Pair Studio (`superai-palettes-harmony`)

Pure Python 3.12 stdlib color-wheel harmony builder generating OKLCH/HSL brand schemes with verified WCAG accent and surface pairings.

纯 Python 3.12 标准库实现的色轮和谐配色与强调色搭配工坊。

## Supported Schemes / 支持的和谐规则

`complementary`, `split_complementary`, `triadic`, `tetradic`, `analogous`, `monochromatic`.

## Tools / MCP 工具

| Tool | Description |
| --- | --- |
| `generate_harmony_scheme` | Rotate a base hex color around the OKLCH or HSL wheel into a named harmony scheme with semantic roles and contrast checks. |
| `compare_all_harmonies` | Generate a compact overview of all 6 harmony schemes derived from one seed hex color. |
| `pair_accent_with_surface` | Evaluate an accent color against light and dark surfaces and recommend accessible button/badge ink. |
| `export_harmony_css` | Export a harmony scheme as `:root` and `[data-theme="dark"]` CSS custom properties. |

## CLI Usage / 命令行用法

```bash
python -m src.palettes_harmony --list-tools

python -m src.palettes_harmony --tool generate_harmony_scheme --args '{"seed": "#2563eb", "scheme": "split_complementary", "space": "oklch"}'

python -m src.palettes_harmony --tool export_harmony_css --args '{"seed": "#2563eb", "scheme": "triadic"}'
```

## License / 许可

MIT — Copyright (c) 2026 SuperAI Open-Source Community.
