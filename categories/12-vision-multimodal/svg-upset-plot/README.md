# SVG UpSet Intersection Matrix / SVG UpSet 多集合交集矩阵图

Pure-Python UpSet multi-set intersection-matrix SVG generator with zero network calls and zero third-party dependencies.
纯 Python UpSet 多集合交集矩阵图 SVG 生成插件，零网络请求、零第三方依赖。

## Features / 功能特性

- **Exact Exclusive Intersections / 精确互斥交集**: Computes disjoint bitmask intersections for 2 to 8 named sets, sorted by size or intersection degree.
- **Subset Filtering / 交集筛选**: Filters intersections by `min_size`, `min_degree`, `max_degree`, or required included set.
- **Exclusivity & Affinity / 独占度与亲和度**: Summarizes exclusive-only counts, shared overlap counts, and pairwise Jaccard similarity.
- **Accessible UpSet SVG / 无障碍 UpSet SVG**: Draws top intersection size bars, bottom binary dot-matrix with connecting vertical degree lines, left marginal set-size bars, and `<title>` tooltips in `light`/`dark` themes.
- **Markdown Export / Markdown 导出**: Outputs a sorted intersection breakdown table.

## Tools / 工具列表

| Tool | Description / 说明 |
| --- | --- |
| `compute_upset_intersections` | Compute exact exclusive multi-set intersections and marginal totals. / 计算精确互斥交集与边际集合总数。 |
| `filter_upset_subsets` | Filter intersections by size, degree, or included set. / 按规模、阶数或必含集合筛选交集。 |
| `summarize_set_exclusivity` | Compute exclusive-only shares and pairwise Jaccard scores. / 计算各集合独占率与成对 Jaccard 指数。 |
| `render_upset_svg` | Render accessible dark/light UpSet intersection-matrix SVG. / 渲染明暗主题无障碍 UpSet 交集矩阵 SVG。 |
| `export_upset_markdown` | Export top intersections as Markdown table. / 导出主要交集 Markdown 表格。 |

## CLI Usage / 命令行用法

```bash
python -m src.svg_upset_plot --list-tools
python -m src.svg_upset_plot --tool compute_upset_intersections --args '{"sets":{"Web":["u1","u2","u3"],"Mobile":["u2","u3","u4"],"CLI":["u3","u5"]}}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

sets = {
    "Web": ["u1", "u2", "u3", "u4"],
    "Mobile": ["u2", "u3", "u5"],
    "API": ["u3", "u4", "u6"],
    "CLI": ["u4", "u7"],
}
result = handle_tool("render_upset_svg", {"sets": sets, "title": "Channel Overlap", "theme": "dark"})
assert result["ok"] is True
svg_markup = result["result"]["svg"]
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
