# BM25 + Dense Score RRF Hybrid Fusion Lab / BM25 与向量检索 RRF 混合重排实验室

`superai-rag-hybrid-ranker` is a pure-stdlib MCP plugin for fusing sparse (BM25) and dense score rankings via RRF, min-max, or z-score fusion, applying MMR diversity reranking, and measuring NDCG@k/MRR.

本插件为纯 Python 3.12 标准库实现的混合检索重排实验室，支持 RRF、Min-Max 与 Z-Score 多路分数融合、MMR 多样性重排及 NDCG@k / MRR 指标评估。

## Tools / 工具清单

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `fuse_rankings` | Fuses two or more ranked result lists using `rrf`, `minmax`, or `zscore` weighted score fusion. | 使用 `rrf`、`minmax` 或 `zscore` 策略融合两路或多路检索排序列表。 |
| `mmr_rerank` | Reranks candidate documents balancing fused relevance score and TF-IDF diversity using MMR. | 结合融合相关性得分与 TF-IDF 差异度执行 MMR 多样性重排。 |
| `measure_ranking_metrics` | Computes NDCG@k, MRR, and recall@k for a ranked list against graded relevance labels. | 针对分级相关性标注计算排序结果的 NDCG@k、MRR 与 Recall@k。 |
| `compare_fusion_methods` | Runs `rrf`, `minmax`, and `zscore` side by side on labeled queries and recommends the best fusion strategy. | 在标注查询集上横向对比三种融合策略并推荐最优方案。 |

## CLI Usage / 命令行用法

```bash
python -m src.rag_hybrid_ranker --list-tools
python -m src.rag_hybrid_ranker --tool fuse_rankings --args '{"lists":{"bm25":[{"id":"d1","score":12},{"id":"d2","score":8}],"dense":[{"id":"d2","score":0.9},{"id":"d3","score":0.7}]},"method":"rrf"}'
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
