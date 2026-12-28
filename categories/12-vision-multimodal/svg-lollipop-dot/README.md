# SVG Lollipop & Cleveland Dot / SVG 棒棒糖与哑铃差值图

Pure-Python Cleveland dot-plot and dual-cohort lollipop/dumbbell gap chart SVG generator with zero network calls and zero third-party dependencies.
纯 Python 克利夫兰点图与双群组棒棒糖/哑铃差值图 SVG 生成插件，零网络请求、零第三方依赖。

## Features / 功能特性

- **Single & Dual Modes / 单序列与双群组模式**: Supports ranked single-value `lollipop` charts and dual-cohort `dumbbell` (Cleveland gap) comparisons.
- **Gap & Delta Ranking / 差距与增幅排序**: Identifies largest positive/negative gaps, mean absolute delta, and improved/declined counts.
- **Accessible SVG / 无障碍 SVG**: Draws clean horizontal stems, color-coded endpoint dots, right-aligned delta callout badges, legend, and `<title>` tooltips in `light`/`dark` themes.
- **Markdown Export / Markdown 导出**: Produces a tidy ranked comparison table.

## Tools / 工具列表

| Tool | Description / 说明 |
| --- | --- |
| `compute_lollipop_stats` | Compute ranked items, deltas, % changes, and absolute gaps. / 计算排序项、差值、变化率与绝对差距。 |
| `find_largest_gaps` | Return top-K widest gaps and mean absolute gap. / 返回前 K 个最大差距及平均绝对差值。 |
| `rank_cohort_summary` | Summarize improved, declined, and tied counts across cohorts. / 统计上升、下降与持平条目数。 |
| `render_lollipop_svg` | Render accessible dark/light lollipop or dumbbell SVG. / 渲染明暗主题无障碍棒棒糖或哑铃图 SVG。 |
| `export_lollipop_markdown` | Export comparison metrics as Markdown table. / 导出对比结果 Markdown 表格。 |

## CLI Usage / 命令行用法

```bash
python -m src.svg_lollipop_dot --list-tools
python -m src.svg_lollipop_dot --tool find_largest_gaps --args '{"items":[{"label":"API","first":80,"second":94},{"label":"Web","first":72,"second":68}]}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

items = [
    {"label": "Search", "first": 74, "second": 91},
    {"label": "Docs", "first": 68, "second": 82},
    {"label": "Billing", "first": 88, "second": 81},
]
result = handle_tool(
    "render_lollipop_svg",
    {"items": items, "mode": "dumbbell", "first_label": "2025", "second_label": "2026", "title": "CSAT Shift", "theme": "dark"},
)
assert result["ok"] is True
svg_markup = result["result"]["svg"]
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
