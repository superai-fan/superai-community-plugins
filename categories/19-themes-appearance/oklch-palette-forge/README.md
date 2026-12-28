# OKLCH Perceptual Palette & Scale Forge (`superai-oklch-palette-forge`)

Bilingual design-system color toolkit built with pure Python 3.12 standard library.

纯 Python 3.12 标准库实现的感知均匀色彩空间与设计令牌工坊。

## Features / 核心功能

- **Exact Color Math / 精确色彩换算**: sRGB ↔ Linear sRGB ↔ Oklab ↔ OKLCH conversions using exact transfer curves and Ottosson matrices.
- **Perceptual Gamut Mapping / 感知色域映射**: Binary-search chroma reduction in OKLCH to stay strictly within sRGB while preserving lightness and hue.
- **11-Step Scales / 11 阶感知色阶**: Generates `50`–`950` ramps with configurable chroma curve, hue drift, and harmony rotation.
- **WCAG 2.1 Contrast Audit / 对比度审计**: Pairwise ratios, AA/AAA grades, best-ink selector, and full accessible pairing matrix.
- **Token Export / 令牌导出**: CSS custom properties (`:root` + optional dark inversion, hex or `oklch(...)`), DTCG-style JSON, and Tailwind color object export.

## Tools / MCP 工具

| Tool | Description |
| --- | --- |
| `convert_color` | Convert hex or OKLCH coordinates across sRGB, linear RGB, Oklab, OKLCH, CSS string, and relative luminance. |
| `generate_scale` | Build an 11-step (`50`–`950`) gamut-mapped perceptual scale and optional harmony schemes. |
| `audit_contrast` | Evaluate WCAG 2.1 contrast ratio for a pair or compute all accessible pairs in a scale. |
| `export_tokens` | Export one or more named scales as CSS custom properties, design-token JSON, or Tailwind config snippet. |

## CLI Usage / 命令行用法

```bash
python -m src.oklch_palette_forge --list-tools

python -m src.oklch_palette_forge --tool convert_color --args '{"hex": "#3b82f6"}'

python -m src.oklch_palette_forge --tool generate_scale --args '{"name": "brand", "seed": "#3b82f6", "hue_drift": 6}'

python -m src.oklch_palette_forge --tool audit_contrast --args '{"foreground": "#0f172a", "background": "#f8fafc"}'

python -m src.oklch_palette_forge --tool export_tokens --args '{"palettes": {"brand": "#3b82f6"}, "format": "css", "include_dark": true}'
```

## License / 许可

MIT — Copyright (c) 2026 SuperAI Open-Source Community.
