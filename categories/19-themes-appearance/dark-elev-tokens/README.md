# Material/Apple Surface Elevation Token Lab (`superai-dark-elev-tokens`)

Pure Python 3.12 stdlib generator for tonal surface elevation ladders, hairline borders, and fallback-safe glassmorphism CSS tokens.

纯 Python 3.12 标准库实现的深浅表面层级、发丝边框与毛玻璃令牌工坊。

## Modes / 支持模式

- `light` — Soft neutral canvas with subtle tonal depth and crisp hairlines.
- `dark` — Tonal lift overlays (0%–16% tint mix) with rim highlights.
- `high_contrast` — Strong opaque surfaces and high-visibility borders for accessibility.

## Tools / MCP 工具

| Tool | Description |
| --- | --- |
| `generate_surface_tokens` | Compute tonal elevation levels 0–5, hairline borders, and text-contrast checks for a mode and optional brand tint. |
| `generate_glass_layer` | Emit `backdrop-filter: blur(...) saturate(...)` glassmorphism CSS with solid `@supports not` fallback. |
| `export_elevation_css` | Export paired `light`, `dark`, and `high_contrast` CSS custom properties and glass utility class. |
| `compare_surface_modes` | Compare computed elevation surface hex values and text contrast across all 3 modes. |

## CLI Usage / 命令行用法

```bash
python -m src.dark_elev_tokens --list-tools

python -m src.dark_elev_tokens --tool generate_surface_tokens --args '{"mode": "dark", "tint_hex": "#3b82f6"}'

python -m src.dark_elev_tokens --tool generate_glass_layer --args '{"mode": "dark", "blur_px": 16}'
```

## License / 许可

MIT — Copyright (c) 2026 SuperAI Open-Source Community.
