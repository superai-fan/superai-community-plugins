# Graph Path Recall / 知识图谱路径联想召回器

Pure-Python 3.12 stdlib knowledge-graph traversal and associative memory recall engine.
纯 Python 3.12 标准库离线知识图谱遍历与联想记忆召回插件。

- Homepage: <https://superai.fan/plugins/graph-path-recall>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Shortest Path Finding**: Supports unweighted BFS and weighted Dijkstra shortest-path traversal across directed or undirected knowledge graphs.
  **最短路径查询**：支持有向/无向图上的 BFS 与加权最短路径查找并返回关系链。
- **Spreading Activation (PPR-lite)**: Runs iterative Personalized PageRank-lite activation from seed nodes to surface associatively relevant memories.
  **扩散激活召回**：从种子节点出发执行个性化 PageRank 迭代，发现多跳关联记忆。
- **K-Hop Subgraph Extraction**: Extracts focused k-hop neighborhoods around seed nodes with optional edge-type filtering and node caps.
  **k 跳子图提取**：围绕种子节点按跳数与关系类型提取精简上下文子图。
- **Hub & Bridge Ranking**: Computes degree centrality, component stats, and bridge/articulation node candidates for structural insight.
  **枢纽与桥接分析**：识别高连接度枢纽节点与关键桥接割点。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `shortest_path` | Find the shortest path (BFS or weighted) between two nodes with relation labels. |
| `spreading_activation` | Run Personalized PageRank-lite associative recall from weighted seed nodes. |
| `extract_subgraph` | Extract a k-hop neighborhood subgraph around seed nodes. |
| `rank_hubs_bridges` | Compute degree centrality, connected components, and bridge/articulation nodes. |
| `graph_summary` | Summarize node/edge counts, density, relation distribution, and isolated nodes. |

## CLI Usage / 命令行用法

```bash
python -m src.graph_path_recall --list-tools
python -m src.graph_path_recall --tool shortest_path --args '{"edges": [{"src": "a", "dst": "b", "rel": "uses"}], "source": "a", "target": "b"}'
```

## Python API Example / Python 调用示例

```python
from src.graph_path_recall import handle_tool

edges = [{"src": "bm25", "dst": "rrf", "rel": "fuses_with"}, {"src": "rrf", "dst": "recall", "rel": "improves"}]
out = handle_tool("spreading_activation", {"edges": edges, "seeds": ["bm25"], "top_k": 3})
print(out["ok"], out["result"]["ranked"][0]["node"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
