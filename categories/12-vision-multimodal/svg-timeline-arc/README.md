# Curved Arc Diagram SVG Forge / 时序弧线关系图 SVG 生成器

Pure-Python 3.12 stdlib curved arc-diagram SVG generator for ordered events, dependencies, and cross-references with zero external dependencies and zero network calls.
纯 Python 3.12 标准库弯曲弧线图 SVG 生成插件，零外部依赖、零网络调用。

- Homepage: <https://superai.fan/plugins/svg-timeline-arc>
- License: MIT

## Features / 核心功能

- **Span-Proportional Curved Arcs**: Places forward links above the baseline and backward/feedback links below with arc height proportional to node span.
  **跨度比例弧线**：正向引用绘制于基线上方，回向依赖绘制于下方，弧高与跨度成正比。
- **Degree-Sized Nodes & Hub Stats**: Scales node radii by connection degree and reports total span, hubs, and long-range links.
  **度数缩放与枢纽统计**：节点半径随连接度缩放并识别关键枢纽节点与长跨度引用。
- **Linear Reordering**: Minimizes total arc span via a greedy local swap heuristic and exports accessible dark/light SVGs with `<title>` tooltips.
  **线性重排优化**：使用贪心交换缩短总弧长并输出无障碍明暗主题 SVG。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `compute_arc_metrics` | Compute node degrees, hub node, forward/backward counts, and span stats. |
| `compute_arc_layout` | Compute 1D node coordinates, radii, and semicircular arc heights. |
| `render_arc_svg` | Render an accessible dark/light curved arc-diagram SVG. |
| `reorder_linear_layout` | Optimize node ordering to reduce total arc span length. |
| `find_long_range_arcs` | Identify arcs whose index span exceeds `min_span`. |

## CLI Usage / 命令行用法

```bash
python -m src.svg_timeline_arc --list-tools
python -m src.svg_timeline_arc --tool compute_arc_metrics --args '{"nodes":["Init","Build","Test","Ship"],"links":[["Init","Build"],["Build","Test"],["Test","Ship"],["Ship","Init"]]}'
```

## Python API Example / Python 调用示例

```python
from src.svg_timeline_arc import handle_tool

out = handle_tool("render_arc_svg", {
    "nodes": ["Spec", "Code", "QA", "Release"],
    "links": [["Spec", "Code"], ["Code", "QA"], ["QA", "Release"], ["QA", "Code"]],
    "title": "Pipeline Arcs",
})
print(out["ok"], out["result"]["arc_count"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
