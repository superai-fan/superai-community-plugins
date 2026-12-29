# Radial Sunburst Chart SVG Forge / 径向旭日图层级 SVG 生成器

Pure-Python 3.12 stdlib hierarchical radial sunburst chart SVG generator with zero external dependencies and zero network calls.
纯 Python 3.12 标准库径向层级旭日图 SVG 生成插件，零外部依赖、零网络调用。

- Homepage: <https://superai.fan/plugins/svg-sunburst-gen>
- License: MIT

## Features / 核心功能

- **Multi-Ring Angular Partitioning**: Recursively computes proportional arc angles across arbitrary tree depths.
  **多环比例分配**：按层级递归计算圆弧起止角度与占比。
- **Depth-Faded Palettes & Center KPI**: Assigns top-level branch colors fading smoothly by depth with a center summary label.
  **层级渐隐配色与中心摘要**：顶层分支着色并随深度渐隐，中心显示总计 KPI。
- **Branch Pruning & Accessible SVG**: Collapses tiny leaves below `min_share` into `Other` and renders dark/light SVGs with `<title>` tooltips.
  **分支合并与无障碍 SVG**：支持合并小分支并输出明暗主题 SVG。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `compute_sunburst_arcs` | Compute angular arc partitions for a hierarchical tree. |
| `compute_hierarchy_summary` | Summarize total value, depth, leaf count, and top branches. |
| `render_sunburst_svg` | Render an accessible dark/light multi-ring radial sunburst SVG. |
| `prune_small_branches` | Collapse sibling leaves below `min_share` into an `Other` node. |
| `export_sunburst_table` | Flatten sunburst arcs into tabular rows with depth and share %. |

## CLI Usage / 命令行用法

```bash
python -m src.svg_sunburst_gen --list-tools
python -m src.svg_sunburst_gen --tool compute_hierarchy_summary --args '{"root":{"name":"Total","children":[{"name":"A","value":60},{"name":"B","value":40}]}}'
```

## Python API Example / Python 调用示例

```python
from src.svg_sunburst_gen import handle_tool

out = handle_tool("render_sunburst_svg", {
    "root": {"name": "Budget", "children": [{"name": "Eng", "children": [{"name": "API", "value": 40}, {"name": "DB", "value": 25}]}, {"name": "Sales", "value": 35}]},
    "title": "Spend Sunburst",
})
print(out["ok"], out["result"]["arc_count"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
