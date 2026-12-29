# BM25 k1/b Parameter & Stopword Tuner (`superai-rag-bm25-tuner`)

**English** | Pure Python 3.12 stdlib MCP plugin that tunes BM25 `(k1, b)` hyperparameters and stopword lists offline on labeled query-document corpora, reporting MRR, NDCG@k, Recall@k, and term-IDF diagnostics.

**中文** | 纯 Python 3.12 标准库 MCP 插件，在离线标注查询-文档语料上对 BM25 的 `(k1, b)` 参数与停用词列表进行网格搜索调优，输出 MRR、NDCG@k、Recall@k 与词项 IDF 诊断。

## Tools / 工具列表

| Tool | Description (EN / ZH) |
| --- | --- |
| `search_bm25` | Run BM25 ranking for one query with custom `k1`, `b`, and stopwords / 按指定参数运行单次 BM25 排序 |
| `grid_tune_bm25` | Grid-search `(k1, b)` pairs maximizing MRR/NDCG@k/Recall@k / 网格搜索最优 `(k1, b)` 参数组合 |
| `compare_stopword_modes` | Compare retrieval quality with vs without stopword removal / 对比开启与关闭停用词过滤的检索指标 |
| `inspect_corpus_stats` | Report doc-length variance and candidate corpus stopwords / 统计文档长度分布并推荐高频低区分度停用词 |

## CLI Usage / 命令行用法

```bash
python -m src.rag_bm25_tuner --list-tools
python -m src.rag_bm25_tuner --tool inspect_corpus_stats --args '{"docs":[{"id":"d1","text":"prefix cache speeds up inference"}]}'
```
