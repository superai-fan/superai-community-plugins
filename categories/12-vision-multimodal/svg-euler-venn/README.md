# SVG Euler & Venn Diagram / SVG 比例韦恩与欧拉图

Pure-Python proportional 2-set and 3-set Venn/Euler overlap diagram SVG generator with zero network calls and zero third-party dependencies.
纯 Python 比例 2 集合与 3 集合韦恩/欧拉重叠图 SVG 生成插件，零网络请求、零第三方依赖。

## Features / 功能特性

- **Exact Region Counts / 精确分区统计**: Accepts either raw member lists per set or explicit disjoint region counts for 2-set or 3-set inputs.
- **Area-Proportional 2-Set Solver / 双圆面积比例求解**: Solves circle radii and center separation via bisection so lens intersection area matches the exact overlap count.
- **Overlap & Inclusion Analytics / 重叠与包含分析**: Computes Jaccard similarity, exclusivity ratios, dominant overlap pairs, and subset/disjoint flags.
- **Accessible SVG / 无障碍 SVG**: Renders crisp dark/light SVG diagrams with counts, percentages, legends, and `<title>` tooltips.
- **Region Table Export / 分区表导出**: Emits structured breakdown records and a Markdown summary table.

## Tools / 工具列表

| Tool | Description / 说明 |
| --- | --- |
| `compute_set_regions` | Compute disjoint region counts, totals, percentages, and Jaccard index. / 计算互斥分区计数、总数、百分比与 Jaccard 指数。 |
| `solve_two_set_geometry` | Solve area-proportional circle radii and distance for 2-set Euler diagrams. / 二分求解双集合欧拉图的面积比例圆半径与圆心距。 |
| `analyze_set_overlaps` | Analyze exclusivity, subset/disjoint flags, and dominant pairs. / 分析独占率、包含/不相交关系与主要交集。 |
| `render_venn_svg` | Render accessible dark/light 2-set or 3-set Venn/Euler SVG. / 渲染明暗主题无障碍 2/3 集合韦恩欧拉图 SVG。 |
| `export_region_table` | Export region breakdown records and Markdown summary table. / 导出分区明细列表与 Markdown 汇总表。 |

## CLI Usage / 命令行用法

```bash
python -m src.svg_euler_venn --list-tools
python -m src.svg_euler_venn --tool compute_set_regions --args '{"sets":{"Search":["a","b","c"],"Chat":["b","c","d","e"]}}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

result = handle_tool(
    "render_venn_svg",
    {
        "labels": ["Search", "Chat"],
        "regions": {"only_a": 40, "only_b": 25, "ab": 15},
        "title": "Feature Overlap",
        "theme": "light",
    },
)
assert result["ok"] is True
svg_markup = result["result"]["svg"]
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
