# Deterministic Identicon & Pixel Avatar Lab (`pixel-svg-avatar`)

**确定性像素头像与几何图腾工坊** — Zero-dependency pure Python 3.12 MCP plugin generating SHA-256 hash-seeded symmetric pixel avatars, geometric SVG identicons, WCAG palette contrast audits, and standalone zero-CDN HTML gallery sheets.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `generate_pixel_avatar` | Generate a deterministic 8x8/12x12/16x16 symmetric pixel avatar as standalone SVG and ASCII grid. | 生成确定性 8x8/12x12/16x16 对称像素头像 SVG 与字符预览。 |
| `generate_geometric_identicon` | Generate a crisp symmetric geometric polygon/ring identicon SVG from any seed string. | 根据任意种子字符串生成对称几何图腾 SVG。 |
| `audit_avatar_palette` | Check hex color pairs for WCAG relative luminance contrast ratio and AA/AAA readiness. | 计算配色相对亮度与 WCAG AA/AAA 对比度等级。 |
| `export_avatar_gallery` | Export a batch of seeds into a standalone zero-CDN HTML avatar showcase sheet. | 批量导出零外部 CDN 的 HTML 像素头像展示墙。 |

## CLI Usage / 命令行用法

```bash
python -m src.pixel_svg_avatar --list-tools
python -m src.pixel_svg_avatar --tool generate_pixel_avatar --args '{"seed": "alice", "grid_size": 8, "palette": "cyber"}'
python -m src.pixel_svg_avatar --tool generate_geometric_identicon --args '{"seed": "superai", "size": 160}'
python -m src.pixel_svg_avatar --tool export_avatar_gallery --args '{"seeds": ["alpha", "beta", "gamma"]}'
```

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
