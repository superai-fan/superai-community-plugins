# BM25 Hybrid Recall / BM25 混合记忆检索器

Pure-Python 3.12 stdlib hybrid memory retriever combining BM25, character n-grams, tag boosts, Reciprocal Rank Fusion (RRF), and recency decay.
纯 Python 3.12 标准库离线混合记忆检索插件，融合 BM25、字符 n-gram、标签加权、倒数排名融合 (RRF) 与时间衰减。

- Homepage: <https://superai.fan/plugins/bm25-hybrid-recall>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **EN + CJK Tokenization**: Lowercases English words, drops optional stopwords, and emits CJK character bigrams (with unigram fallback for single-character runs).
  **中英文分词**：支持英文词项与中文双字切分（单字自动回退为 unigram）。
- **Hybrid Ranking with RRF**: Fuses BM25 inverted-index scores, char n-gram cosine similarity, and tag overlap boosts using Reciprocal Rank Fusion.
  **RRF 混合排序**：将 BM25、字符 n-gram 余弦相似度与标签匹配结果进行倒数排名融合。
- **Filters & Recency Decay**: Filters memories by tags, source, and timestamp window, then applies configurable half-life exponential decay.
  **过滤与时间衰减**：支持按标签、来源、时间范围过滤并施加半衰期衰减。
- **Explainability & Evaluation**: Breaks down per-document term/n-gram/tag scores and evaluates Recall@K, Precision@K, Hit@K, MRR, and NDCG@K.
  **可解释与离线评估**：输出单条记忆的完整得分拆解，并支持 Recall@K、MRR 与 NDCG@K 评估。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `build_index` | Build an inverted index summary with document lengths, IDF stats, and tag counts. |
| `hybrid_search` | Query memory records with BM25 + char n-gram + tag RRF fusion, filters, and decay. |
| `explain_match` | Produce a detailed per-term BM25, n-gram, tag, and RRF breakdown for one document. |
| `tokenize_text` | Inspect EN+CJK word tokens, char n-grams, and term frequencies for input text. |
| `evaluate_recall` | Compute Recall@K, Precision@K, Hit@K, MRR, and NDCG@K on labeled queries. |

## CLI Usage / 命令行用法

```bash
python -m src.bm25_hybrid_recall --list-tools
python -m src.bm25_hybrid_recall --tool tokenize_text --args '{"text": "记忆检索 BM25 hybrid"}'
```

## Python API Example / Python 调用示例

```python
from src.bm25_hybrid_recall import handle_tool

docs = [
    {"id": "m1", "text": "Python async retry backoff strategy", "tags": ["python", "reliability"]},
    {"id": "m2", "text": "中文记忆检索使用 BM25 与 RRF 融合", "tags": ["memory", "cjk"]},
]
out = handle_tool("hybrid_search", {"documents": docs, "query": "记忆检索 RRF", "top_k": 2})
print(out["ok"], out["result"]["results"][0]["id"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
