# Random-Hyperplane LSH Index / 超平面LSH余弦检索索引

Pure-Python (stdlib only, zero network) Random-Hyperplane Locality-Sensitive Hashing (SimHash) approximate cosine nearest-neighbor index with margin-ordered multi-probe expansion and recall@K tuning.

纯 Python（仅标准库、零网络）随机超平面局部敏感哈希（LSH）近似余弦近邻索引，支持按投影边界排序的多探测扩展、召回率评测与超参数调优。

## Features / 核心特性

- **Seeded Gaussian Hyperplanes**: Deterministic multi-table SimHash signatures mapping high-dimensional vectors to binary buckets.
- **Margin-Ordered Multi-Probe**: Flips weakest-margin bits first (`|dot(v, h_i)|` smallest) to boost recall without scanning the whole index.
- **Recall@K vs Brute-Force Eval**: Measures exact recall parity, candidate fraction scanned, and speedup factor.
- **Parameter Sweep Tuner**: Grid-searches `(num_tables, num_probes)` to hit a target recall with minimal candidate scans.
- **Hash Signature Explainer**: Exposes exact dot-product projections, bitstrings, and Hamming distances between vectors.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
|------|------------------|-----------|
| `build_index` | Build multi-table hyperplane LSH index and bucket stats | 构建多表超平面 LSH 索引与桶统计 |
| `query_approx` | Query top-K cosine neighbors with optional multi-probe | 支持多探测的近似余弦 k 近邻检索 |
| `evaluate_recall` | Measure recall@K and candidate fraction vs brute force | 评测相对暴力检索的召回率与剪枝比 |
| `tune_multiprobe` | Sweep tables and probes to meet target recall | 扫描表数与探测数满足目标召回 |
| `explain_hash` | Inspect projections, bitstrings & Hamming distance | 解释向量投影值、签名与汉明距离 |

## CLI Usage / 命令行用法

```bash
python -m src.lsh_cosine_index --list-tools
python -m src.lsh_cosine_index --tool query_approx --args '{"vectors":[{"id":"a","vec":[1,0,0]},{"id":"b","vec":[0.9,0.1,0]}],"query":[1,0,0],"k":1}'
```

## Python API / Python 调用示例

```python
from src import handle_tool

vecs = [
    {"id": "v1", "vec": [1.0, 0.2, 0.0]},
    {"id": "v2", "vec": [0.9, 0.3, 0.1]},
    {"id": "v3", "vec": [0.0, 0.0, 1.0]},
]
res = handle_tool("query_approx", {"vectors": vecs, "query": [1.0, 0.2, 0.05], "k": 2, "num_probes": 2})
print(res["result"]["neighbors"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
