# Icon Library Zero-JS Contact Sheet HTML (`superai-svg-icon-preview`)

Pure Python 3.12 stdlib generator for zero-CDN, zero-JS light/dark SVG icon contact sheets and Markdown catalog tables.

纯 Python 3.12 标准库实现的图标库零脚本预览目录页与 Markdown 索引生成器。

## Tools / MCP 工具

| Tool | Description |
| --- | --- |
| `summarize_icon_library` | Inspect named SVG icons reporting `viewBox`, byte size, primitive count, and stroke summary. |
| `render_contact_sheet_html` | Build a standalone zero-CDN, zero-JS HTML contact sheet previewing every icon on light and dark backgrounds. |
| `render_catalog_markdown` | Export a structured Markdown icon inventory table with dimensions, primitives, and byte weights. |
| `filter_icons_by_tag` | Group or filter icon names by keyword prefix/token for organized catalog sections. |

## CLI Usage / 命令行用法

```bash
python -m src.svg_icon_preview --list-tools

python -m src.svg_icon_preview --tool summarize_icon_library --args '{"icons": {"clock": "<svg viewBox=\"0 0 24 24\" stroke-width=\"2\"><circle cx=\"12\" cy=\"12\" r=\"9\"/></svg>"}}'
```

## License / 许可

MIT — Copyright (c) 2026 SuperAI Open-Source Community.
