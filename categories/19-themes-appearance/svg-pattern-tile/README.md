# Accessible Hatch & Pattern Fill SVG Lab (`svg-pattern-tile`)

色盲友好斜纹网点填充纯 SVG 工坊 — Pure Python 3.12 stdlib MCP plugin generating reusable SVG `<pattern>` defs (`diagonal`, `crosshatch`, `dots`, `stripes_h`, `stripes_v`, `chevron`) paired with CVD-safe palettes for accessible charts and maps.

## Tools / 工具列表

| Tool | Description (EN / ZH) |
| --- | --- |
| `generate_pattern_def` | Build a single reusable SVG `<pattern>` tile definition / 生成单个可复用 SVG 纹理填充定义 |
| `generate_pattern_sheet` | Bundle multiple CVD-safe pattern+color pairs into `<defs>` / 批量生成多系列无障碍 `<defs>` 集合 |
| `render_pattern_preview` | Render a standalone zero-CDN SVG preview card of pattern swatches / 生成纯 SVG 纹理色卡预览 |
| `list_pattern_types` | List supported texture geometries and chart pairing tips / 查看支持的纹理几何类型 |

## CLI Usage / 命令行用法

```bash
python -m src.svg_pattern_tile --list-tools
python -m src.svg_pattern_tile --tool generate_pattern_def --args '{"pattern_type": "crosshatch", "pattern_id": "pat-1"}'
python -m src.svg_pattern_tile --tool generate_pattern_sheet --args '{"series": ["A", "B", "C"]}'
```

## Testing / 测试

```bash
python -m pytest -q
```
