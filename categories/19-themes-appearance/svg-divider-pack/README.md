# Geometric Section Divider SVG Pack (`svg-divider-pack`)

几何页面分割线纯 SVG 套装生成器 — Pure Python 3.12 stdlib MCP plugin generating deterministic geometric SVG section dividers (`zigzag`, `scallop`, `bracket`, `chevron`, `slant_split`, `steps`) with flip controls and zero-CDN CSS data-URI export.

## Tools / 工具列表

| Tool | Description (EN / ZH) |
| --- | --- |
| `generate_divider` | Build one geometric SVG section divider / 生成单个几何页面分割线 SVG |
| `generate_divider_pack` | Bundle all 6 geometric dividers in one brand palette / 一键生成全部 6 款风格套装 |
| `export_divider_pack_css` | Export zero-CDN CSS `background-image` and `mask-image` rules / 导出零 CDN CSS 遮罩样式 |
| `list_divider_styles` | List available geometric divider styles / 查看全部支持的几何分割线类型 |

## CLI Usage / 命令行用法

```bash
python -m src.svg_divider_pack --list-tools
python -m src.svg_divider_pack --tool generate_divider --args '{"style": "scallop", "fill_color": "#4f46e5"}'
python -m src.svg_divider_pack --tool generate_divider_pack --args '{"fill_color": "#0f172a"}'
```

## Testing / 测试

```bash
python -m pytest -q
```
