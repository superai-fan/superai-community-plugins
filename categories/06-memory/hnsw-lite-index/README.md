# HNSW Lite Index / 轻量分层近似近邻索引器

Pure-Python 3.12 stdlib layered proximity-graph ANN index (HNSW/NSW-lite) for offline vector memory retrieval.
纯 Python 3.12 标准库离线分层邻近图近似近邻 (HNSW/NSW-lite) 向量索引插件。

- Homepage: <https://superai.fan/plugins/hnsw-lite-index>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Deterministic Layered Graph**: Builds a multi-layer navigable small-world graph using deterministic hash-seeded level assignment and bounded degree `M`.
  **确定性分层图**：基于哈希种子分配层级并构建最大度数为 `M` 的可导航小世界图。
- **Cosine & L2 ANN Search**: Greedy upper-layer descent plus beam-width `ef_search` search at layer 0 returning ranked hits and distance-evaluation counts.
  **余弦与 L2 近似检索**：上层贪心下降结合底层 `ef_search` 束搜索，返回近邻结果与距离计算次数。
- **Parameter Tuning**: Sweeps `(M, ef_search)` combinations to map Recall@K vs average distance evaluations.
  **参数调优扫描**：遍历 `(M, ef_search)` 组合并对比召回率与计算开销。
- **Exact-Scan Benchmark**: Measures Recall@K and speedup ratio (evals saved) against brute-force exact scan.
  **精确扫描基准**：评估相对暴力精确扫描的 Recall@K 与计算节省倍数。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `build_index` | Build a deterministic layered proximity-graph index and return layer/degree stats. |
| `ann_search` | Query float vectors using HNSW-lite greedy+beam search with `cosine` or `l2`. |
| `benchmark_recall` | Measure Recall@K and distance-eval speedup vs brute-force exact search. |
| `tune_params` | Sweep `(M, ef_search)` configs and recommend the cheapest hitting `target_recall`. |
| `inspect_layers` | Inspect layer node counts, average degree, and entry-point details. |

## CLI Usage / 命令行用法

```bash
python -m src.hnsw_lite_index --list-tools
python -m src.hnsw_lite_index --tool inspect_layers --args '{"vectors": [{"id": "a", "values": [1, 0]}, {"id": "b", "values": [0, 1]}], "m": 4}'
```

## Python API Example / Python 调用示例

```python
from src.hnsw_lite_index import handle_tool

vecs = [{"id": f"v{i}", "values": [float(i), float(i % 3)]} for i in range(12)]
out = handle_tool("ann_search", {"vectors": vecs, "query": [5.0, 2.0], "top_k": 3, "m": 4, "ef_search": 8})
print(out["ok"], out["result"]["results"][0]["id"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
