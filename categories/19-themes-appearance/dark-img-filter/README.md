# Dark-Mode Media, Diagram & Invert CSS Helper (`superai-dark-img-filter`)

Pure Python 3.12 stdlib generator and simulator for dark-mode image, diagram, logo, and chart CSS filters.

纯 Python 3.12 标准库实现的深色模式图片、图表、线框图与徽标 CSS 滤镜生成与模拟助手。

## Media Profiles / 媒体类型预设

- `photo` — Gentle brightness dimming with subtle contrast lift (no inversion).
- `illustration` — Balanced dimming and slight desaturation for colorful artwork.
- `line_art` — Soft invert + hue-rotate to preserve accents while eliminating white glare.
- `chart` — Hue-preserving invert tuned for light-background plots and data figures.
- `logo_dark` — Clean invert-to-light rule for monochrome dark brand marks.
- `screenshot_light` — Comfort dimming for captured light-mode UI screenshots.
- `video` — Light dimming without altering motion color accuracy.

## Tools / MCP 工具

| Tool | Description |
| --- | --- |
| `get_media_filter` | Generate adaptive CSS filter rule and hover-restore option for a media type and strength. |
| `simulate_filter_swatch` | Simulate how a sample hex color transforms under brightness, contrast, saturation, invert, and hue-rotate. |
| `export_media_stylesheet` | Emit scoped `[data-theme="dark"]` and optional `prefers-color-scheme: dark` CSS rules for all media types. |
| `audit_media_filter_css` | Flag dark-mode filter mistakes such as inverting photos or omitting hue-rotate on color charts. |

## CLI Usage / 命令行用法

```bash
python -m src.dark_img_filter --list-tools

python -m src.dark_img_filter --tool get_media_filter --args '{"media_type": "chart", "intensity": 1.0}'

python -m src.dark_img_filter --tool export_media_stylesheet --args '{"include_media_query": true}'
```

## License / 许可

MIT — Copyright (c) 2026 SuperAI Open-Source Community.
