# Seamless Geometric SVG Background Forge (`superai-svg-pattern-forge`)

Pure Python 3.12 stdlib generator for seamless geometric SVG tiles and CSS `data:image/svg+xml` backgrounds.

纯 Python 3.12 标准库实现的无缝几何 SVG 底纹与 CSS 背景生成器。

## Pattern Library / 内置纹理

`dots`, `grid`, `crosshatch`, `diagonal_stripes`, `chevron`, `isometric`, `waves`, `diamonds`.

## Tools / MCP 工具

| Tool | Description |
| --- | --- |
| `generate_pattern` | Render a seamless geometric SVG tile, CSS `background-image` data-URI rule, and contrast telemetry. |
| `audit_pattern_contrast` | Evaluate alpha-composited pattern contrast and visual subtlety guidance (subtle/balanced/bold). |
| `render_preview_html` | Build a self-contained zero-CDN HTML preview card displaying the generated pattern tile. |
| `list_pattern_types` | Return all supported pattern generators and default parameters. |

## CLI Usage / 命令行用法

```bash
python -m src.svg_pattern_forge --list-tools

python -m src.svg_pattern_forge --tool generate_pattern --args '{"pattern": "grid", "size": 24, "opacity": 0.14}'

python -m src.svg_pattern_forge --tool audit_pattern_contrast --args '{"foreground": "#0f172a", "background": "#ffffff", "opacity": 0.12}'
```

## License / 许可

MIT — Copyright (c) 2026 SuperAI Open-Source Community.
