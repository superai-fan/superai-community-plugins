# SVG Icon Sprite Sheet & Symbol Compiler (`superai-svg-sprite-pack`)

Pure Python 3.12 stdlib SVG sprite compiler generating `<svg><symbol id="..."></symbol></svg>` bundles with collision-free IDs.

纯 Python 3.12 标准库实现的 SVG 图标雪碧图与 `<symbol>` 编译器。

## Features / 核心功能

- **Safe XML Parsing / 安全 XML 解析**: Uses `xml.etree.ElementTree`, rejects DTD/entity declarations, and strips `<script>` / `foreignObject` elements.
- **Collision-Free IDs / ID 防冲突**: Prefixes symbol IDs and rewrites internal `url(#...)` references per icon.
- **Manifest & Usage Snippets / 清单与示例**: Outputs symbol manifest JSON, byte-reduction telemetry, and `<use href="#...">` snippets.
- **Zero-CDN Preview / 零外链预览**: Generates a standalone HTML icon gallery for visual inspection.

## Tools / MCP 工具

| Tool | Description |
| --- | --- |
| `compile_sprite` | Merge named standalone SVG icons into a single `<svg><symbol>` sprite sheet with manifest. |
| `list_sprite_symbols` | Parse an existing SVG sprite sheet and return all symbol IDs, viewBoxes, and duplicate-ID warnings. |
| `render_sprite_gallery` | Compile icons into a self-contained zero-CDN HTML gallery previewing every symbol. |
| `build_usage_snippets` | Emit ready-to-paste `<svg><use href="#..."/></svg>` markup for each symbol ID. |

## CLI Usage / 命令行用法

```bash
python -m src.svg_sprite_pack --list-tools

python -m src.svg_sprite_pack --tool compile_sprite --args '{"icons": {"home": "<svg viewBox=\"0 0 24 24\"><path d=\"M3 10l9-7 9 7\"/></svg>"}, "prefix": "ic-"}'
```

## License / 许可

MIT — Copyright (c) 2026 SuperAI Open-Source Community.
