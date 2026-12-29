# Before/After Theme Visual Token Diff HTML (`superai-theme-diff-report`)

Pure Python 3.12 stdlib theme snapshot differ computing Delta-E perceptual shifts, WCAG contrast regressions, and zero-CDN HTML swatch diff reports.

纯 Python 3.12 标准库实现的主题改版前后视觉令牌对比与色卡差异报告生成器。

## Tools / MCP 工具

| Tool | Description |
| --- | --- |
| `diff_theme_palettes` | Compare two named hex token maps computing Delta-E, lightness/hue shifts, and WCAG contrast deltas. |
| `render_diff_html` | Render a zero-CDN, zero-JS side-by-side HTML swatch comparison report with status badges. |
| `render_diff_markdown` | Export a concise Markdown diff table highlighting contrast improvements and regressions. |
| `measure_color_shift` | Measure exact CIE76 Delta-E, lightness delta, and hue delta between two hex colors. |

## CLI Usage / 命令行用法

```bash
python -m src.theme_diff_report --list-tools

python -m src.theme_diff_report --tool measure_color_shift --args '{"before": "#2563eb", "after": "#1d4ed8"}'
```

## License / 许可

MIT — Copyright (c) 2026 SuperAI Open-Source Community.
