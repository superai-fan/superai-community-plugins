# Graph Algorithms Toolkit / 图算法与拓扑分析工具包

Pure-Python 3.12 stdlib graph algorithms library for weighted directed and undirected graphs with zero third-party packages and zero network calls.
纯 Python 3.12 标准库有向/无向加权图算法工具包，零外部依赖、零联网调用。

- Homepage: <https://superai.fan>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Traversals & Shortest Paths**: Runs BFS/DFS traversal order with parent tree and depths, plus heap-based Dijkstra shortest path and distance table for non-negative weights.
  **遍历与最短路径**：输出 BFS/DFS 访问序、深度与最短路径树，并支持 Dijkstra 加权最短路径。
- **Topological Sort & Cycle Detection**: Kahn topological ordering for DAGs with exact cycle path extraction when cyclic dependencies exist.
  **拓扑排序与环检测**：Kahn 算法输出执行序，遇环时精确返回环路节点。
- **Components & Bridges**: Computes undirected connected components (or weakly connected for directed graphs) and Tarjan bridge edges representing single points of failure.
  **连通分量与桥检测**：识别孤岛子图与关键脆弱连边。
- **Kruskal MST & Centrality**: Builds Minimum Spanning Tree via Union-Find and calculates degree, closeness, and normalized betweenness centrality rankings.
  **最小生成树与中心性**：支持 Kruskal MST 与度/接近/介数中心性计算。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `traverse_graph` | Run BFS or DFS traversal from a start node returning order, depths, and parents. |
| `shortest_path` | Compute Dijkstra shortest path and distances on non-negative weighted graphs. |
| `topological_sort` | Compute topological ordering for a DAG or report a cycle path. |
| `components_and_mst` | Find connected components, bridge edges, and Kruskal MST weight/edges. |
| `node_centrality` | Compute degree, closeness, and betweenness centrality metrics per node. |

## CLI Usage / 命令行用法

```bash
python -m src.graph_algo_kit --list-tools
python -m src.graph_algo_kit --tool shortest_path --args '{"edges": [["A","B",2],["B","C",3],["A","C",10]], "source": "A", "target": "C"}'
```

## Python API Example / Python 调用示例

```python
from src.graph_algo_kit import handle_tool

out = handle_tool("topological_sort", {"edges": [["build", "test"], ["test", "deploy"]]})
print(out["ok"], out["result"]["order"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
