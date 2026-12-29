# Retrieval Top-K Cutoff & Threshold Tuner / 检索 Top-K 截断与相关性阈值调优器

`superai-rag-rerank-eval` is a pure-stdlib MCP plugin for sweeping similarity thresholds and top-K cutoffs over labeled retrieval logs to balance recall, precision, F1, and wasted context tokens.

本插件为纯 Python 3.12 标准库实现的检索阈值与 Top-K 调优器，在标注检索日志上生成精确率/召回率/F1 曲线、量化噪声 Token 损耗并推荐最优截断参数。

## Tools / 工具清单

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `sweep_thresholds` | Sweeps candidate similarity thresholds over labeled query logs reporting macro precision, recall, F1, and wasted tokens. | 在标注检索日志上扫描相似度阈值，输出宏平均精确率、召回率、F1 与浪费 Token。 |
| `sweep_topk` | Sweeps top-K cutoffs (1..max_k) computing recall@k, precision@k, F1@k, and context token efficiency. | 扫描 Top-K 截断值并计算 recall@k、precision@k、F1@k 与上下文效率。 |
| `find_optimal_cutoff` | Jointly searches `(top_k, threshold)` grid maximizing F1 subject to optional `min_recall` and `max_tokens_per_query`. | 在最低召回率与单查询 Token 预算约束下联合搜索最优 `(top_k, threshold)`。 |
| `measure_score_separation` | Reports mean/gap statistics separating relevant vs irrelevant score distributions to assess reranker quality. | 统计相关与不相关文档得分均值间隔与 AUC 代理值，评估重排器区分度。 |

## CLI Usage / 命令行用法

```bash
python -m src.rag_rerank_eval --list-tools
python -m src.rag_rerank_eval --tool sweep_topk --args '{"logs":[{"hits":[{"id":"d1","score":0.9,"relevant":true,"tokens":50}]}],"k_values":[1,3]}'
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
