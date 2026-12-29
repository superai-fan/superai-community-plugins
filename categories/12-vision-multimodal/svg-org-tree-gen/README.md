# Tidy Org-Chart & Tree SVG Forge / 组织架构树与决策树 SVG 生成器

Pure-Python 3.12 stdlib Reingold-Tilford-lite tidy-tree layout engine and accessible dark/light SVG generator for org charts and decision trees.
纯 Python 3.12 标准库整洁树自动布局与组织架构图/决策树 SVG 生成插件，零外部依赖、零网络调用。

- Homepage: <https://superai.fan/plugins/svg-org-tree-gen>
- License: MIT

## Features / 核心功能

- **Tidy-Tree Layout**: Computes non-overlapping horizontal centering for arbitrary hierarchies using leaf-slot assignment (Reingold-Tilford-lite).
  **整洁树布局**：自动计算无重叠居中节点坐标与层级间距。
- **Collapsible Depth Support**: Supports `max_depth` pruning with `+N` hidden-descendant badges and metadata.
  **可折叠深度**：支持按 `max_depth` 折叠并显示隐藏子树数量徽章。
- **Metrics, Paths & Table Export**: Reports span of control, balance ratio, root-to-node breadcrumbs, and flattened indented rows.
  **指标与导出**：统计管理跨度、树平衡度、节点路径及扁平表格视图。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `compute_tree_metrics` | Compute node/leaf counts, depth, branching factor, and span of control. |
| `compute_tidy_layout` | Compute tidy-tree node coordinates and orthogonal edge connectors. |
| `render_org_tree_svg` | Render an accessible dark/light org-chart or decision-tree SVG. |
| `find_tree_path` | Return the breadcrumb path from root to a target node. |
| `flatten_tree_table` | Flatten hierarchy into rows with depth, parent, and child counts. |

## CLI Usage / 命令行用法

```bash
python -m src.svg_org_tree_gen --list-tools
python -m src.svg_org_tree_gen --tool compute_tree_metrics --args '{"root":{"id":"ceo","label":"CEO","children":[{"id":"cto","label":"CTO"}]}}'
```

## Python API Example / Python 调用示例

```python
from src.svg_org_tree_gen import handle_tool

out = handle_tool("render_org_tree_svg", {
    "root": {"id": "ceo", "label": "CEO", "role": "Exec", "children": [{"id": "vp", "label": "VP Eng", "role": "Engineering"}]},
    "title": "Org Chart",
})
print(out["ok"], out["result"]["node_count"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
