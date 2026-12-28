# KG Centrality & k-Core Suite / 知识图谱中心性套件

Pure-Python (stdlib only, zero network) knowledge-graph centrality suite implementing Brandes betweenness, Wasserman-Faust closeness, power-iteration eigenvector and Katz centralities, k-core decomposition, and a unified hub leaderboard.

纯 Python（仅标准库、零网络）知识图谱中心性分析套件，实现 Brandes 介数中心性、Wasserman-Faust 接近中心性、幂迭代特征向量与 Katz 中心性、k-核分解及综合枢纽排名。

## Features / 核心特性

- **Brandes Betweenness Centrality**: Exact shortest-path dependency accumulation for directed or undirected graphs.
- **Wasserman-Faust Closeness**: Disconnected-graph safe normalized closeness centrality.
- **Eigenvector & Katz Centrality**: Iterative solvers with convergence residuals and attenuation controls.
- **k-Core Decomposition**: Exact peeling algorithm computing per-node coreness, degeneracy `k_max`, and k-shells.
- **Unified Hub Leaderboard**: Combines all centrality metrics and coreness into one consensus entity ranking.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
|------|------------------|-----------|
| `betweenness_centrality` | Compute Brandes betweenness bridge scores | 计算 Brandes 介数中心性得分 |
| `closeness_centrality` | Compute normalized closeness centrality | 计算归一化接近中心性 |
| `eigenvector_katz` | Compute eigenvector and Katz centralities | 计算特征向量与 Katz 中心性 |
| `k_core_decomposition` | Run k-core peeling and emit shells & degeneracy | 执行 k-核分解并输出壳层 |
| `hub_leaderboard` | Unified multi-metric KG hub ranking table | 输出多指标融合枢纽排行榜 |

## CLI Usage / 命令行用法

```bash
python -m src.kg_centrality_hub --list-tools
python -m src.kg_centrality_hub --tool hub_leaderboard --args '{"edges":[["a","b"],["b","c"],["c","d"]]}'
```

## Python API / Python 调用示例

```python
from src import handle_tool

edges = [["a", "b"], ["b", "c"], ["c", "d"], ["b", "d"]]
res = handle_tool("hub_leaderboard", {"edges": edges, "directed": False})
print(res["result"]["leaderboard"][:2])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
