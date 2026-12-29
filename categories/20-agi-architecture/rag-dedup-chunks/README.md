# Near-Duplicate Corpus Chunk Deduplicator (`superai-rag-dedup-chunks`)

**English** | Pure Python 3.12 stdlib MCP plugin that detects exact and near-duplicate RAG corpus chunks using n-gram shingling, deterministic MinHash signatures, and exact Jaccard verification while merging source provenance lists.

**中文** | 纯 Python 3.12 标准库 MCP 插件，使用 n-gram Shingling、确定性 MinHash 签名与精确 Jaccard 校验识别并合并 RAG 语料中的精确/近似重复切片，完整保留来源溯源记录。

## Tools / 工具列表

| Tool | Description (EN / ZH) |
| --- | --- |
| `find_duplicate_pairs` | Find exact and near-duplicate chunk pairs above threshold / 查找超过相似度阈值的重复切片对 |
| `deduplicate_chunks` | Collapse near-duplicate clusters keeping canonical chunk + provenance / 合并近似重复簇并保留规范切片与溯源清单 |
| `estimate_minhash_similarity` | Compute MinHash estimate vs exact Jaccard for two texts / 计算两段文本的 MinHash 估算与精确 Jaccard 相似度 |
| `summarize_corpus_redundancy` | Report unique ratio, duplicate clusters, and savings / 汇总语料唯一率、重复簇与预计存储/索引节省 |

## CLI Usage / 命令行用法

```bash
python -m src.rag_dedup_chunks --list-tools
python -m src.rag_dedup_chunks --tool deduplicate_chunks --args '{"chunks":[{"id":"c1","text":"prefix caching lowers latency"},{"id":"c2","text":"prefix caching lowers latency!"}]}'
```
