# Dedupe SimHash Lab / SimHash 与 MinHash 近重复去重器

Pure-Python 3.12 stdlib SimHash and MinHash/LSH near-duplicate memory detector.
纯 Python 3.12 标准库离线 SimHash 与 MinHash/LSH 近重复记忆检测与去重工具。

- Homepage: <https://superai.fan/plugins/dedupe-simhash-lab>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **64-Bit SimHash Fingerprints**: Computes deterministic weighted 64-bit SimHash over EN+CJK bigrams/shingles and measures pairwise Hamming distance.
  **64 位 SimHash 指纹**：基于中英文词项与双字 shingle 生成稳定指纹并计算汉明距离。
- **MinHash & Jaccard Estimation**: Builds deterministic MinHash signatures and compares estimated vs exact Jaccard overlap.
  **MinHash 相似度估算**：生成确定性 MinHash 签名并对比估算与精确 Jaccard。
- **LSH Candidate Banding**: Groups MinHash signatures into LSH bands to quickly surface near-duplicate candidate pairs.
  **LSH 分桶召回**：利用局部敏感哈希分桶高效找出近重复候选对。
- **Canonical Deduplication**: Clusters near-duplicate memories and retains canonical entries using `longest`, `newest`, or `highest_score`.
  **规范去重保留**：对近重复簇按长度、时间或评分策略选出保留条目。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `compute_simhash` | Compute 64-bit SimHash hex fingerprint and token shingle stats for texts. |
| `compare_pair` | Compare two texts using SimHash Hamming distance, MinHash Jaccard, and exact Jaccard. |
| `minhash_lsh_pairs` | Find candidate near-duplicate pairs using MinHash signatures and LSH banding. |
| `dedupe_memories` | Cluster near-duplicate memories (via SimHash or MinHash) and keep canonical entries. |
| `benchmark_dedupe` | Compare SimHash vs MinHash precision/recall against exact Jaccard labels. |

## CLI Usage / 命令行用法

```bash
python -m src.dedupe_simhash_lab --list-tools
python -m src.dedupe_simhash_lab --tool compare_pair --args '{"left": "hybrid bm25 memory search", "right": "hybrid bm25 memory retrieval"}'
```

## Python API Example / Python 调用示例

```python
from src.dedupe_simhash_lab import handle_tool

docs = [
    {"id": "d1", "text": "Use exponential retry backoff with jitter for RPC calls"},
    {"id": "d2", "text": "Use exponential retry backoff with jitter for RPC requests"},
    {"id": "d3", "text": "Markdown heading chunker preserves document context"},
]
out = handle_tool("dedupe_memories", {"documents": docs, "method": "simhash", "max_hamming": 12})
print(out["ok"], out["result"]["kept_count"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
