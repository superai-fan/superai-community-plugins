# Light-to-Dark Palette Elevation Mapper (`superai-dark-mode-mapper`)

Pure Python 3.12 stdlib light-to-dark UI theme compiler with elevation surface ramps and WCAG contrast enforcement.

纯 Python 3.12 标准库实现的浅色转深色配色映射器，内置表面层级与 WCAG 对比度自动保障。

## Features / 核心功能

- **Elevation Surfaces / 深色层级表面**: Builds `bg-0` (canvas) through `bg-4` (popover/modal) across `slate`, `neutral`, `zinc`, `oled`, and `midnight` styles.
- **Semantic Hue Preservation / 语义色相保留**: Lifts dark accents and softens oversaturated light-mode colors to prevent halation on dark surfaces.
- **Contrast Enforcement / 对比度自动保障**: Tunes text (`4.5:1` AA / `7.0:1` AAA) and borders (`3.0:1` UI) against target elevation backgrounds.
- **Dual-Theme Export / 双主题导出**: Outputs `:root` light tokens plus `[data-theme="dark"]` and optional `@media (prefers-color-scheme: dark)` CSS.

## Tools / MCP 工具

| Tool | Description |
| --- | --- |
| `generate_elevation_ramp` | Build a 5-step dark surface elevation ladder (`bg-0`–`bg-4`) with optional brand tint. |
| `map_light_to_dark` | Transform a light semantic palette into a contrast-verified dark palette with per-token audit. |
| `audit_elevation_contrast` | Evaluate text, muted text, border, and accent contrast ratios across all 5 surface elevations. |
| `export_dual_theme_css` | Export paired light/dark CSS custom properties with optional prefers-color-scheme wrapper. |

## CLI Usage / 命令行用法

```bash
python -m src.dark_mode_mapper --list-tools

python -m src.dark_mode_mapper --tool generate_elevation_ramp --args '{"style": "slate", "brand_tint": "#3b82f6"}'

python -m src.dark_mode_mapper --tool map_light_to_dark --args '{"style": "slate", "target_text_ratio": 7.0}'

python -m src.dark_mode_mapper --tool export_dual_theme_css --args '{"style": "midnight", "include_media_query": true}'
```

## License / 许可

MIT — Copyright (c) 2026 SuperAI Open-Source Community.
