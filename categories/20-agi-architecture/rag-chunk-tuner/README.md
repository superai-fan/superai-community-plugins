# RAG Chunking & Retrieval Quality Tuner / RAG 切片策略与检索调优器

`superai-rag-chunk-tuner` is a pure-stdlib MCP plugin for comparing document chunking strategies, auditing chunk boundary integrity, and benchmarking offline TF-IDF retrieval quality.

本插件为纯 Python 3.12 标准库实现的 RAG 切片与检索调优工具，支持多种文本分块策略对比、边界完整性检查及离线 TF-IDF 召回率评测。

## Tools / 工具清单

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `chunk_document` | Splits text using `fixed`, `sliding`, `sentence`, or `heading` strategy with bilingual token estimation and overlap stats. | 使用定长、滑动窗口、按句或按 Markdown 标题策略切片，并输出双语 Token 统计与重叠率。 |
| `analyze_chunks` | Audits chunk list quality: token variance, CV, boundary integrity (mid-sentence cuts), heading context retention, and duplicate ratio. | 审计分块质量，包括 Token 方差、变异系数、句中断裂率、标题上下文保持与重复率。 |
| `measure_recall` | Runs offline TF-IDF cosine retrieval over labeled queries to compute recall@k, MRR, hit@1, and context token efficiency. | 基于标注查询集执行离线 TF-IDF 余弦检索，计算 recall@k、MRR、hit@1 与上下文 Token 效率。 |
| `compare_strategies` | Runs a grid of chunking strategies against the same document and queries, ranking them by composite retrieval & structure score. | 在同一文档与查询集上横向对比多种切片策略，按检索与结构综合分排序并给出推荐。 |

## CLI Usage / 命令行用法

```bash
python -m src.rag_chunk_tuner --list-tools
python -m src.rag_chunk_tuner --tool chunk_document --args '{"text":"# Title\nFirst sentence. Second sentence.","strategy":"sentence","max_tokens":12}'
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
