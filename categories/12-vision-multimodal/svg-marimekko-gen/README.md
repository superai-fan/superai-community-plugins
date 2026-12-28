# Marimekko Mosaic Chart SVG Forge / 马赛克变宽堆叠图 SVG 生成器

Pure-Python 3.12 stdlib Marimekko/mosaic variable-width stacked bar chart generator with independence residuals and accessible dark/light SVGs.
纯 Python 3.12 标准库马赛克变宽堆叠图 SVG 生成与交叉表残差分析插件，零外部依赖、零网络调用。

- Homepage: <https://superai.fan/plugins/svg-marimekko-gen>
- License: MIT

## Features / 核心功能

- **Variable-Width Mosaic Layout**: Encodes category total volume as column width and sub-segment share as stacked height.
  **变宽堆叠布局**：列宽映射类别总量，纵向高度映射子类占比。
- **Pearson Independence Residuals**: Identifies over- or under-represented category/segment cells relative to expected independence counts.
  **独立性残差分析**：计算标准皮尔逊残差以识别显著偏离独立分布的单元格。
- **Accessible SVG & Markdown Export**: Generates dark/light SVGs with label-fit suppression, legends, `<title>` tooltips, and GFM Markdown cross-tabs.
  **SVG 与 Markdown 导出**：支持明暗主题 SVG 与交叉表 Markdown 输出。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `compute_marimekko_stats` | Compute column totals, market shares, segment shares, and grand total. |
| `compute_mosaic_layout` | Compute pixel rectangles for every variable-width stacked segment. |
| `render_marimekko_svg` | Render an accessible dark/light Marimekko/mosaic SVG chart. |
| `compute_independence_residuals` | Compute expected counts and Pearson standardized residuals. |
| `export_mosaic_markdown` | Export a GFM Markdown cross-tab table with percentages. |

## CLI Usage / 命令行用法

```bash
python -m src.svg_marimekko_gen --list-tools
python -m src.svg_marimekko_gen --tool compute_marimekko_stats --args '{"categories":["North","South"],"series":[{"name":"Web","values":[60,30]},{"name":"App","values":[40,70]}]}'
```

## Python API Example / Python 调用示例

```python
from src.svg_marimekko_gen import handle_tool

out = handle_tool("render_marimekko_svg", {
    "categories": ["NA", "EU", "APAC"],
    "series": [{"name": "Enterprise", "values": [120, 80, 60]}, {"name": "SMB", "values": [80, 40, 100]}],
    "title": "Revenue Mix",
})
print(out["ok"], out["result"]["cell_count"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
