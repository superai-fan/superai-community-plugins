# Layered DAG Flow SVG Layout / 分层有向图自动布局与 SVG 流程图

Pure-Python 3.12 stdlib Sugiyama-lite layered DAG layout engine and accessible SVG flowchart generator with zero external dependencies and zero network calls.
纯 Python 3.12 标准库分层有向图（Sugiyama-lite）自动布局与 SVG 流程图生成插件，零外部依赖、零网络调用。

- Homepage: <https://superai.fan/plugins/svg-flow-layout>
- License: MIT

## Features / 核心功能

- **Topological Ranking & Cycle Handling**: Assigns longest-path layers while safely identifying feedback/cycle edges.
  **分层与环路检测**：基于最长路径分配层级并自动识别回边环路。
- **Barycenter Crossing Reduction**: Runs multi-pass barycenter ordering and quantifies edge crossings before and after optimization.
  **重心法减交叉**：执行多轮重心排序并输出优化前后交叉边统计。
- **Accessible SVG Flowcharts**: Renders `TB` or `LR` dark/light SVGs with box/diamond shapes, directional arrowheads, edge labels, `<title>` tooltips, and safe XML escaping.
  **无障碍 SVG 流程图**：支持横向/纵向布局、矩形/菱形节点、箭头标记与安全转义。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `assign_layers` | Assign topological ranks to DAG nodes and detect feedback/cycle edges. |
| `minimize_crossings` | Reduce inter-layer edge crossings via barycenter sweeps. |
| `compute_dag_layout` | Compute node coordinates and routed edge paths (`TB` or `LR`). |
| `render_flow_svg` | Render an accessible dark/light SVG flowchart with arrows and tooltips. |
| `analyze_dag_structure` | Report sources, sinks, depth, max width, isolated nodes, and cycles. |

## CLI Usage / 命令行用法

```bash
python -m src.svg_flow_layout --list-tools
python -m src.svg_flow_layout --tool analyze_dag_structure --args '{"nodes":["a","b","c"],"edges":[["a","b"],["b","c"]]}'
```

## Python API Example / Python 调用示例

```python
from src.svg_flow_layout import handle_tool

out = handle_tool("render_flow_svg", {
    "nodes": [{"id": "s", "label": "Start"}, {"id": "d", "label": "Valid?", "shape": "diamond"}, {"id": "e", "label": "Ship"}],
    "edges": [{"from": "s", "to": "d"}, {"from": "d", "to": "e", "label": "yes"}],
    "direction": "LR",
})
print(out["ok"], out["result"]["node_count"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
