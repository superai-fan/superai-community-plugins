# Force-Directed Network SVG Forge / 力导向网络拓扑与社区聚类 SVG 生成器

Pure-Python 3.12 stdlib deterministic Fruchterman-Reingold force-directed graph layout, community clustering, and accessible node-link SVG generator.
纯 Python 3.12 标准库确定性力导向图布局、社区聚类与节点连线 SVG 生成插件，零外部依赖、零网络调用。

- Homepage: <https://superai.fan/plugins/svg-network-force>
- License: MIT

## Features / 核心功能

- **Deterministic Force Layout**: Computes reproducible Fruchterman-Reingold `(x, y)` coordinates with cooling schedule and canvas clamping.
  **确定性力导向布局**：使用可复现种子的 Fruchterman-Reingold 算法计算节点坐标。
- **Community Clustering & Metrics**: Runs label-propagation clustering and reports degree, density, components, clustering coefficient, and hub node.
  **社区聚类与拓扑指标**：内置标签传播聚类，计算网络密度、连通分量、聚集系数与枢纽节点。
- **Accessible Node-Link SVG**: Renders dark/light graphs with degree-scaled nodes, community colors, edge thickness, and `<title>` tooltips.
  **无障碍拓扑 SVG**：输出按度数缩放、按社区着色的明暗主题 SVG。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `compute_force_layout` | Compute deterministic Fruchterman-Reingold `(x, y)` node positions. |
| `compute_network_metrics` | Compute density, components, average clustering coefficient, and hub node. |
| `detect_clusters_lpa` | Detect graph communities via deterministic label propagation. |
| `render_network_svg` | Render an accessible dark/light clustered node-link SVG graph. |
| `export_graph_json` | Export node coordinates, community IDs, and links as structured JSON. |

## CLI Usage / 命令行用法

```bash
python -m src.svg_network_force --list-tools
python -m src.svg_network_force --tool compute_network_metrics --args '{"nodes":["A","B","C"],"links":[["A","B"],["B","C"],["C","A"]]}'
```

## Python API Example / Python 调用示例

```python
from src.svg_network_force import handle_tool

out = handle_tool("render_network_svg", {
    "nodes": ["A", "B", "C", "D", "E"],
    "links": [["A", "B"], ["B", "C"], ["C", "A"], ["C", "D"], ["D", "E"]],
    "title": "Service Mesh",
})
print(out["ok"], out["result"]["cluster_count"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
