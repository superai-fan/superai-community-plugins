# KD-Tree Spatial Embedding Index / KD树高维近邻索引

Pure-Python (stdlib only, zero network) N-dimensional KD-tree spatial and embedding index supporting balanced builds, exact k-NN and radius search, balance audits, and brute-force comparison benchmarks.

纯 Python（仅标准库、零网络）N 维 KD 树空间与嵌入向量索引，支持平衡构建、精确 k 近邻与半径检索、平衡度审计与暴力扫描基准对比。

## Features / 核心特性

- **Balanced Median Construction**: Builds trees using either `cyclic` axis rotation or `max_spread` variance splitting.
- **Exact k-NN Search**: Max-heap backtracking with hyperplane distance pruning under `euclidean` or `manhattan` distance.
- **Exact Radius Search**: Finds all vectors within a target radius with visited-node and pruning efficiency metrics.
- **Brute-Force Verification**: Benchmarks KD-tree against linear scan, confirming exact recall@K parity and node-visit reductions.
- **Balance & Axis Audit**: Reports ideal vs actual depth, depth histogram, and per-axis spread statistics.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
|------|------------------|-----------|
| `build_index` | Build balanced N-D KD-tree and report stats | 构建平衡 KD 树并返回统计信息 |
| `query_knn` | Exact k-NN search with hyperplane pruning | 精确 k 近邻检索与剪枝统计 |
| `query_radius` | Exact radius search within Euclidean/Manhattan ball | 精确半径范围检索与距离排序 |
| `benchmark_vs_bruteforce` | Verify recall@K and compare visits vs brute force | 对比暴力扫描的召回与访问比 |
| `audit_balance` | Inspect height skew, depth histogram, and axis spread | 审计树平衡度与坐标轴分布 |

## CLI Usage / 命令行用法

```bash
python -m src.kd_tree_spatial --list-tools
python -m src.kd_tree_spatial --tool query_knn --args '{"points":[{"id":"p1","vec":[1,2]},{"id":"p2","vec":[8,9]}],"query":[0,0],"k":1}'
```

## Python API / Python 调用示例

```python
from src import handle_tool

pts = [
    {"id": "a", "vec": [0.0, 0.0, 1.0]},
    {"id": "b", "vec": [0.2, 0.1, 0.9]},
    {"id": "c", "vec": [5.0, 5.0, 5.0]},
]
res = handle_tool("query_knn", {"points": pts, "query": [0.1, 0.0, 1.0], "k": 2})
print(res["result"]["neighbors"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
