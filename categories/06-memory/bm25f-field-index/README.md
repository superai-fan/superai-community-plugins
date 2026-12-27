# BM25F Multi-Field Search Index / BM25F多字段加权索引

Pure-Python (stdlib only, zero network) Robertson-Zaragoza BM25F multi-field search engine for structured agent memories (`title`, `tags`, `body`, or custom fields) with EN + CJK bigram tokenization, score explanations, and field-weight tuning.

纯 Python（仅标准库、零网络）BM25F 多字段加权检索引擎，支持 `title`/`tags`/`body` 等自定义字段的独立长度归一化与权重放大、中英文分词、逐字段得分解释和权重调优。

## Features / 核心特性

- **True BM25F Pseudo-TF Saturation**: Combines weighted, length-normalized field frequencies before applying single `k1` saturation.
- **EN + CJK Bigram Tokenization**: Handles English words, numbers, and Chinese character bigrams uniformly across fields.
- **Term-and-Field Score Breakdown**: Explains exact raw TF, length norm, pseudo-TF, IDF, and final contribution for any `(doc_id, query)` pair.
- **Field-Weight Tuning**: Evaluates candidate boost profiles on labeled queries using MRR and NDCG@K.
- **Flat BM25 Comparison**: Contrasts field-boosted BM25F rankings against concatenated flat BM25.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
|------|------------------|-----------|
| `build_index` | Build multi-field inverted stats and IDF table | 构建多字段长度统计与 IDF 词表 |
| `search_bm25f` | Rank memories with weighted BM25F scoring | 执行多字段加权 BM25F 排序检索 |
| `explain_score` | Explain term-by-field BM25F score breakdown | 拆解指定文档的逐词逐字段得分 |
| `tune_field_weights` | Sweep boost presets using MRR and NDCG@K | 基于标注查询评估并推荐最优权重 |
| `compare_vs_flat_bm25` | Compare BM25F vs flat concatenated BM25 | 对比多字段 BM25F 与扁平 BM25 |

## CLI Usage / 命令行用法

```bash
python -m src.bm25f_field_index --list-tools
python -m src.bm25f_field_index --tool search_bm25f --args '{"documents":[{"id":"m1","title":"cache guide","body":"notes"}],"query":"cache"}'
```

## Python API / Python 调用示例

```python
from src import handle_tool

docs = [
    {"id": "d1", "title": "memory eviction policy", "tags": ["lru"], "body": "general notes"},
    {"id": "d2", "title": "weekly update", "tags": ["ops"], "body": "mentioned eviction once"},
]
res = handle_tool("search_bm25f", {"documents": docs, "query": "eviction"})
print(res["result"]["hits"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
