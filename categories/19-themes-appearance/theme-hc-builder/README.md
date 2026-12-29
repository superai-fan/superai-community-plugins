# Forced-Colors & High-Contrast Theme Forge (`superai-theme-hc-builder`)

Pure Python 3.12 stdlib generator for WCAG AAA (`>=7:1`) high-contrast themes and CSS `forced-colors: active` rules.

纯 Python 3.12 标准库实现的高对比度（WCAG AAA）主题与 `forced-colors: active` 系统强制配色生成器。

## Tools / MCP 工具

| Tool | Description |
| --- | --- |
| `build_hc_theme` | Compile semantic brand colors into WCAG AAA (`>=7:1`) high-contrast light or dark theme tokens. |
| `emit_forced_colors_css` | Emit `@media (forced-colors: active)` CSS rules using standard CSS System Color keywords. |
| `export_hc_stylesheet` | Combine high-contrast light/dark `@media (prefers-contrast: more)` tokens with `forced-colors: active` rules. |
| `audit_forced_colors_css` | Inspect existing CSS for forced-colors hazards (borderless cards, `forced-color-adjust: none` abuse, missing focus rings). |

## CLI Usage / 命令行用法

```bash
python -m src.theme_hc_builder --list-tools

python -m src.theme_hc_builder --tool build_hc_theme --args '{"mode": "dark"}'

python -m src.theme_hc_builder --tool export_hc_stylesheet --args '{"prefix": "hc"}'
```

## License / 许可

MIT — Copyright (c) 2026 SuperAI Open-Source Community.
