# Zero-JS CSS/SVG Spinner & Pulse Kit (`svg-loader-kit`)

零脚本纯 SVG 加载动画与减动效套件 — Pure Python 3.12 stdlib MCP plugin generating crisp inline SVG spinners, bouncing dots, pulsing rings, indeterminate bars, and determinate progress rings with full `prefers-reduced-motion: reduce` compliance.

## Tools / 工具列表

| Tool | Description (EN / ZH) |
| --- | --- |
| `generate_svg_loader` | Emit zero-JS SVG loader + reduced-motion CSS keyframes / 生成纯 SVG 加载动画与减动效 CSS |
| `generate_progress_ring` | Render a determinate 0–100% circular SVG progress ring / 生成确定进度百分比圆形 SVG 进度环 |
| `list_loader_presets` | List available loader styles and reduced-motion behavior / 查看支持的加载动画预设与降级策略 |
| `generate_loader_gallery` | Emit a standalone zero-CDN HTML gallery previewing all loaders / 生成零 CDN 动画预览页 |

## CLI Usage / 命令行用法

```bash
python -m src.svg_loader_kit --list-tools
python -m src.svg_loader_kit --tool generate_svg_loader --args '{"kind": "spinner", "color": "#4f46e5"}'
python -m src.svg_loader_kit --tool generate_progress_ring --args '{"percent": 72}'
```

## Testing / 测试

```bash
python -m pytest -q
```
