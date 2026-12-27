# Layered Elevation & Smooth Shadow Generator (`superai-css-shadow-lab`)

Pure Python 3.12 stdlib generator for physically layered CSS `box-shadow` and `drop-shadow` elevation scales.

纯 Python 3.12 标准库实现的多层自然投影与层级阴影体系工坊。

## Features / 核心功能

- **Smooth Multi-Layer Optics / 多层平滑投影**: Stacks exponentially scaled ambient + key-light layers for crisp, soft UI shadows without muddy halos.
- **Light & Dark Themes / 浅深色适配**: Tunes shadow tint, alpha curves, and optional subtle top/inner hairline highlights for dark surfaces.
- **Directional Key Light / 光源方向可控**: Supports adjustable X/Y light angle, softness, spread compensation, and custom tint hex color.
- **Format Exports / 多格式导出**: Outputs CSS `:root` tokens (`--shadow-e1`..`--shadow-e6`), `filter: drop-shadow(...)` stacks, and DTCG JSON.

## Tools / MCP 工具

| Tool | Description |
| --- | --- |
| `generate_elevation_scale` | Generate a complete `e1`–`e6` layered CSS `box-shadow` scale for light or dark themes. |
| `build_layered_shadow` | Build a custom multi-layer `box-shadow` and matching `drop-shadow` stack from optical controls. |
| `export_shadow_tokens` | Export elevation shadow scales as CSS custom properties (`:root` + dark override) or DTCG JSON. |
| `audit_shadow_css` | Inspect existing CSS `box-shadow` strings for muddy opacity, missing layering, or extreme blur radius. |

## CLI Usage / 命令行用法

```bash
python -m src.css_shadow_lab --list-tools

python -m src.css_shadow_lab --tool generate_elevation_scale --args '{"theme": "light", "tint_hex": "#0f172a"}'

python -m src.css_shadow_lab --tool export_shadow_tokens --args '{"format": "css", "include_dark": true}'
```

## License / 许可

MIT — Copyright (c) 2026 SuperAI Open-Source Community.
