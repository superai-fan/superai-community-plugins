# Logo Clearspace, Aspect & Monochrome QA (`superai-brand-logo-grid`)

Pure Python 3.12 stdlib SVG logo specification auditor and monochrome variant builder.

纯 Python 3.12 标准库实现的品牌 Logo 安全边距、宽高比与单色规范审计器。

## Tools / MCP 工具

| Tool | Description |
| --- | --- |
| `audit_logo_svg` | Audit an SVG logo mark for `viewBox`, aspect ratio, unsafe tags, color count, and accessibility `<title>`. |
| `compute_clearspace_spec` | Compute exact clearspace padding, outer exclusion box, and recommended minimum pixel sizes. |
| `make_monochrome_variant` | Generate a monochrome SVG variant (e.g. `#ffffff`, `#0f172a`, or `currentColor`) preserving strokes/fills. |
| `render_clearspace_svg` | Render a standalone zero-CDN SVG spec diagram illustrating the logo's protected exclusion zone. |

## CLI Usage / 命令行用法

```bash
python -m src.brand_logo_grid --list-tools

python -m src.brand_logo_grid --tool compute_clearspace_spec --args '{"width": 160, "height": 40, "unit_ratio": 0.5}'
```

## License / 许可

MIT — Copyright (c) 2026 SuperAI Open-Source Community.
