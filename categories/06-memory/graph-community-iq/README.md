# Graph Community IQ / 知识图谱社区发现分析器

Pure-Python 3.12 stdlib graph community detection (Label Propagation + modularity scoring).
纯 Python 3.12 标准库离线知识图谱社区发现与模块度分析插件。

- Homepage: <https://superai.fan/plugins/graph-community-iq>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Deterministic Label Propagation**: Iteratively assigns nodes to the strongest weighted neighbor community until convergence with stable tie-breaking.
  **确定性标签传播**：按加权邻居标签频次迭代收敛并生成稳定社区划分。
- **Newman-Girvan Modularity**: Scores any candidate partition against expected random-graph edge density (`Q` in `[-0.5, 1.0]`).
  **模块度评分**：量化社区内部紧密度相对随机图期望的增益。
- **Inter-Community Bridge Edges**: Surfaces edges and boundary nodes connecting separate knowledge clusters.
  **跨社区桥接边**：识别连接不同知识簇的关键关系与边界节点。
- **Cluster Comparison (NMI-lite)**: Compares two partitions using Jaccard/Purity agreement to track community stability across updates.
  **社区划分对比**：计算两次划分间的纯度与一致率以监控结构漂移。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `detect_communities` | Partition weighted undirected edges via deterministic Label Propagation and score modularity. |
| `score_modularity` | Compute modularity `Q` and internal/external edge stats for a given partition. |
| `find_bridge_edges` | List inter-community edges and boundary nodes connecting distinct clusters. |
| `compare_partitions` | Compare two community assignments using purity and pairwise agreement (Rand index). |
| `cluster_summaries` | Summarize node count, internal density, top hub node, and external connections per cluster. |

## CLI Usage / 命令行用法

```bash
python -m src.graph_community_iq --list-tools
python -m src.graph_community_iq --tool detect_communities --args '{"edges": [{"src": "a", "dst": "b"}, {"src": "b", "dst": "c"}, {"src": "c", "dst": "a"}]}'
```

## Python API Example / Python 调用示例

```python
from src.graph_community_iq import handle_tool

edges = [
    {"src": "a1", "dst": "a2"}, {"src": "a2", "dst": "a3"}, {"src": "a3", "dst": "a1"},
    {"src": "b1", "dst": "b2"}, {"src": "b2", "dst": "b3"}, {"src": "b3", "dst": "b1"},
    {"src": "a1", "dst": "b1"},
]
out = handle_tool("detect_communities", {"edges": edges})
print(out["ok"], out["result"]["community_count"], out["result"]["modularity"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
