# Color Palette Exporter CSS/JSON/ASE-Text (`palette-export-tv`)

配色方案多格式编译器与语义映射器 — Pure Python 3.12 stdlib MCP plugin converting flat or nested hex palettes into CSS variables, SCSS maps, DTCG JSON tokens, Tailwind-style configs, human-readable ASE-text swatch specs, and Markdown tables with automatic semantic role mapping.

## Tools / 工具列表

| Tool | Description (EN / ZH) |
| --- | --- |
| `export_palette` | Compile a palette to `css`, `scss`, `json`, `tailwind`, `ase_text`, or `markdown` / 编译配色为指定格式 |
| `export_all_formats` | Export all 6 formats simultaneously in a single payload / 一次性导出全部六种格式 |
| `map_semantic_roles` | Map raw palette colors to semantic UI roles via luminance heuristics / 基于亮度推导语义角色映射 |
| `inspect_palette_table` | Compute RGB, HSL, luminance, and recommended ink per swatch / 查看色板 RGB/HSL 与推荐前景文字色 |

## CLI Usage / 命令行用法

```bash
python -m src.palette_export_tv --list-tools
python -m src.palette_export_tv --tool export_palette --args '{"palette": {"brand": "#4f46e5", "surface": "#ffffff"}, "fmt": "css"}'
python -m src.palette_export_tv --tool map_semantic_roles --args '{"palette": {"bg": "#f8fafc", "ink": "#0f172a", "accent": "#2563eb"}}'
```

## Testing / 测试

```bash
python -m pytest -q
```
