# RAG Chunk Reranker / RAG 片段重排引擎

Pure-Python 3.12 stdlib offline passage reranker combining BM25, exact phrase boost, query-term coverage, positional bias, and MMR diversity penalty.
纯 Python 3.12 标准库离线 RAG 检索片段重排器，融合 BM25、精确短语加权、查询词覆盖率、位置偏置与 MMR 多样性惩罚。

- Homepage: <https://superai.fan/plugins/rag-chunk-rerank>
- License: MIT

## Features / 核心功能

- **Transparent Multi-Signal Scoring**: Blends normalized BM25, exact phrase match bonus, query-term coverage, optional upstream retriever score, and early-position boost.
  **多信号可解释评分**：融合归一化 BM25、精确短语命中、查询词覆盖率、上游检索分及首部位置偏置。
- **MMR Diversity Reranking**: Penalizes redundant near-duplicate chunks using tunable `lambda_mmr` and pairwise Jaccard overlap.
  **MMR 多样性重排**：基于可调 `lambda_mmr` 与词袋 Jaccard 抑制重复片段。
- **Reciprocal Rank Fusion (RRF)**: Merges multiple ranked retriever lists cleanly without requiring score calibration.
  **倒数排名融合 (RRF)**：无需分数对齐即可融合多路检索排序结果。
- **Rank-Delta Diagnostics**: Compares pre-rerank vs post-rerank positions and reports promoted/demoted chunks.
  **位次变化诊断**：对比重排前后位次并统计提升/下降幅度。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `rerank_chunks` | Rerank candidate RAG chunks with BM25, phrase boost, coverage, position bias, and MMR. |
| `reciprocal_rank_fusion` | Fuse multiple ranked result lists using Reciprocal Rank Fusion (RRF). |
| `explain_pair` | Compare two chunks against a query to explain why one outranks the other. |
| `evaluate_ranking` | Compute MRR, Hit@K, and NDCG@K given ground-truth relevant chunk IDs. |

## CLI Usage / 命令行用法

```bash
python -m src.rag_chunk_rerank --list-tools
python -m src.rag_chunk_rerank --tool rerank_chunks --args '{"query": "circuit breaker timeout", "chunks": [{"id": "c1", "text": "Configure circuit breaker timeout in gateway."}, {"id": "c2", "text": "Unrelated styling note."}]}'
```

## Python API Example / Python 调用示例

```python
from src.rag_chunk_rerank import handle_tool

out = handle_tool(
    "rerank_chunks",
    {"query": "token budget", "chunks": [{"id": "a", "text": "Set strict token budget caps."}, {"id": "b", "text": "Color palette guide."}]},
)
print(out["ok"], [r["id"] for r in out["result"]["ranked"]])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
