# Hypergraph N-Ary Memory Store / 超图多元关系记忆库

Pure-Python (stdlib only, zero network) hypergraph n-ary memory store representing multi-entity events as hyperedges, with clique/star expansions, co-occurrence search, degree/arity stats, and shortest hyperpath traversal.

纯 Python（仅标准库、零网络）超图多元关系记忆存储，将多实体协同事件直接建模为超边，支持团展开/星形展开、共现检索、度与基数分布统计及最短超路径查找。

## Features / 核心特性

- **N-Ary Event Hyperedges**: Preserves exact group context (meetings, commits, incidents, facts involving 3+ entities) without lossy binary splitting.
- **Clique & Star Expansion**: Converts hypergraphs into standard pairwise or bipartite graphs while reporting expansion blowup ratios.
- **Co-Occurrence Search**: Matches hyperedges containing `all` or `any` seed entities and ranks companion entities by weighted co-occurrence.
- **Degree & Arity Telemetry**: Summarizes vertex degrees, hyperedge sizes, density, and top hub entities.
- **Shortest Hyperpath Search**: BFS traversal returning alternating `(entity -> hyperedge -> entity)` reasoning chains.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
|------|------------------|-----------|
| `build_hypergraph` | Index n-ary hyperedges and emit summary metrics | 构建超图索引并输出结构摘要 |
| `expand_graph` | Perform clique or star expansion to pairwise edges | 执行团展开或星形展开图转换 |
| `cooccurrence_search` | Query shared hyperedges and rank co-occurring nodes | 检索共现超边并排序伴随实体 |
| `degree_stats` | Compute vertex degree and hyperedge arity stats | 统计节点度分布与超边基数 |
| `find_hyperpath` | Find shortest hyperpath between two entities | 查找两实体间的最短超路径 |

## CLI Usage / 命令行用法

```bash
python -m src.hypergraph_mem --list-tools
python -m src.hypergraph_mem --tool cooccurrence_search --args '{"hyperedges":[{"id":"e1","nodes":["alice","bob","proj_x"]}],"seeds":["alice"]}'
```

## Python API / Python 调用示例

```python
from src import handle_tool

edges = [
    {"id": "ev1", "label": "design_review", "nodes": ["alice", "bob", "api_v2"]},
    {"id": "ev2", "label": "deploy", "nodes": ["bob", "carol", "prod"]},
]
res = handle_tool("find_hyperpath", {"hyperedges": edges, "source": "alice", "target": "carol"})
print(res["result"]["path"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
