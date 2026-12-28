# Favicon, Meta-Theme & App-Icon Spec Auditor (`superai-favicon-manifest`)

Pure Python 3.12 stdlib auditor and snippet generator for favicons, `meta[name="theme-color"]`, and multi-platform app-icon manifests.

纯 Python 3.12 标准库实现的网站图标、浅深色主题色 meta 标签与多端图标清单审计器。

## Features / 核心功能

- **HTML `<head>` Audit / HTML 头部审计**: Uses stdlib `html.parser` to check SVG/PNG favicons, `apple-touch-icon`, `manifest`, light/dark `theme-color`, and `color-scheme`.
- **Icon Inventory & Maskable Safety / 图标尺寸与安全区**: Verifies required sizes (`16`, `32`, `180`, `192`, `512`), `maskable` purpose coverage, and safe-zone ratio.
- **Compliant Snippet Builder / 合规模板生成**: Generates drop-in `<head>` tags and `manifest.webmanifest` `icons` array entries.

## Tools / MCP 工具

| Tool | Description |
| --- | --- |
| `audit_head_tags` | Parse HTML `<head>` markup and audit favicons, touch icon, manifest, and light/dark `theme-color` parity. |
| `audit_icon_inventory` | Validate a list of icon specs for required sizes, square ratios, MIME types, and maskable safe zones. |
| `generate_head_snippet` | Generate modern light/dark-aware favicon, touch-icon, manifest, and `theme-color` HTML tags. |
| `check_maskable_safezone` | Check whether artwork bounding box fits within the 80% centered maskable safe zone. |

## CLI Usage / 命令行用法

```bash
python -m src.favicon_manifest --list-tools

python -m src.favicon_manifest --tool generate_head_snippet --args '{"light_color": "#f8fafc", "dark_color": "#0f172a"}'

python -m src.favicon_manifest --tool check_maskable_safezone --args '{"icon_size": 512, "content_size": 384}'
```

## License / 许可

MIT — Copyright (c) 2026 SuperAI Open-Source Community.
