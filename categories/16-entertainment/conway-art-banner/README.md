# ASCII Banner, Box-Drawing & Figlet Studio (`conway-art-banner`)

**终端字符横幅与框线排版艺术工坊** — Zero-dependency pure Python 3.12 MCP plugin for rendering 5x5 bitmap ASCII banners, CJK-width-aware Unicode box-drawing borders, aligned terminal cards, and standalone zero-CDN HTML previews.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `render_ascii_banner` | Render uppercase/numeric text in a crisp 5x5 bitmap font with custom glyph, spacing, and optional border. | 使用 5x5 点阵字体渲染终端字符横幅并支持边框与字符自定义。 |
| `draw_unicode_box` | Wrap multi-line text (CJK-width-aware) inside single/double/rounded/heavy/ascii box borders. | 兼容中日文双倍宽度的多样式 Unicode 框线排版器。 |
| `compose_banner_card` | Combine a bitmap banner header with subtitle and bullet rows inside one framed terminal card. | 将字符横幅标题与副标题/列表组合成一体式终端卡片。 |
| `export_banner_html` | Export any ASCII/Unicode banner text into a standalone zero-CDN dark-terminal HTML preview. | 将字符排版导出为零外部 CDN 的深色终端风 HTML 预览。 |

## CLI Usage / 命令行用法

```bash
python -m src.conway_art_banner --list-tools
python -m src.conway_art_banner --tool render_ascii_banner --args '{"text": "SUPER AI", "glyph": "#", "border": "rounded"}'
python -m src.conway_art_banner --tool draw_unicode_box --args '{"text": "Hello World\n你好世界", "style": "double", "align": "center"}'
```

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
