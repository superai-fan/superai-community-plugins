# CSS color-mix() & OKLCH Tint/Shade Forge (`superai-css-color-mix-gen`)

Pure Python 3.12 stdlib generator for modern `color-mix(in oklch, ...)` interactive state and tint/shade ramps with static hex fallbacks.

纯 Python 3.12 标准库实现的 CSS `color-mix()` 与 OKLCH 明暗色阶生成器。

## Tools / MCP 工具

| Tool | Description |
| --- | --- |
| `mix_colors` | Mix two hex colors in OKLCH or sRGB at a ratio, emitting both static hex and `color-mix(...)` CSS. |
| `build_state_tokens` | Generate `base`, `hover`, `active`, `subtle`, `muted`, `border`, and `ink` tokens from a brand hex. |
| `build_tint_shade_ramp` | Generate symmetric tint (toward white) and shade (toward black) steps with static hex fallbacks. |
| `export_color_mix_css` | Emit progressive-enhancement `:root` CSS using static hex fallbacks upgraded with `@supports (color: color-mix(...))`. |

## CLI Usage / 命令行用法

```bash
python -m src.css_color_mix_gen --list-tools

python -m src.css_color_mix_gen --tool mix_colors --args '{"base_hex": "#2563eb", "mix_hex": "#ffffff", "base_pct": 80, "space": "oklch"}'
```

## License / 许可

MIT — Copyright (c) 2026 SuperAI Open-Source Community.
