# Smooth SVG Section Wave & Blob Generator (`svg-wave-divider`)

平滑页面波浪分割线与有机图形生成器 — Pure Python 3.12 stdlib MCP plugin generating deterministic cubic-Bezier SVG section dividers (`wave`, `curve`, `tilt`, `peaks`), layered wave transitions, smooth Catmull-Rom organic blobs, and zero-CDN CSS data-URI snippets.

## Tools / 工具列表

| Tool | Description (EN / ZH) |
| --- | --- |
| `generate_wave_divider` | Build a single cubic-Bezier SVG section divider / 生成单层平滑波浪或斜切曲线 SVG 分割线 |
| `generate_layered_waves` | Stack multiple translucent or palette-tinted wave layers / 生成多层品牌色渐变波浪过渡 SVG |
| `generate_organic_blob` | Synthesize a smooth closed organic SVG blob from a seed / 根据随机种子生成平滑封闭有机流体 SVG |
| `export_divider_css` | Export zero-CDN CSS `background-image` and `mask-image` snippets / 导出零 CDN 的 CSS data-URI 与遮罩样式 |

## CLI Usage / 命令行用法

```bash
python -m src.svg_wave_divider --list-tools
python -m src.svg_wave_divider --tool generate_wave_divider --args '{"style": "wave", "fill_color": "#4f46e5"}'
python -m src.svg_wave_divider --tool generate_organic_blob --args '{"seed": 7, "points": 8}'
```

## Testing / 测试

```bash
python -m pytest -q
```
