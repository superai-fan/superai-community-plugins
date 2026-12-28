# Multi-Theme SVG Palette Swapper & Linter (`svg-color-recolor`)

多主题 SVG 配色批量映射与重着色器 — Pure Python 3.12 stdlib MCP plugin that safely parses XML SVG shapes, extracts and lints hardcoded colors, swaps palettes via mapping tables, and emits `light`, `dark`, `mono`, and `brand` variants.

## Tools / 工具列表

| Tool | Description (EN / ZH) |
| --- | --- |
| `extract_svg_colors` | Extract unique normalized hex/rgb colors and usage counts / 提取 SVG 中的全部颜色与频次 |
| `recolor_svg` | Replace colors across attributes and inline styles using a map / 按配色映射表批量重着色 SVG |
| `generate_theme_variants` | Emit `light`, `dark`, `mono`, and `brand` SVG variants / 生成多套主题 SVG 变体 |
| `lint_svg_hardcoded_colors` | Flag hardcoded fills/strokes for `currentColor` readiness / 审计 SVG 硬编码色值 |

## CLI Usage / 命令行用法

```bash
python -m src.svg_color_recolor --list-tools
python -m src.svg_color_recolor --tool extract_svg_colors --args '{"svg": "<svg xmlns=\"http://www.w3.org/2000/svg\"><rect fill=\"#111827\"/></svg>"}'
```

## Testing / 测试

```bash
python -m pytest -q
```
