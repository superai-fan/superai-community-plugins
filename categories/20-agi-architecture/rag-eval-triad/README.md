# RAG Faithfulness, Relevance & Context QA / RAG 忠实度相关性与上下文覆盖评测器

`superai-rag-eval-triad` is a pure-stdlib MCP plugin for offline RAG triad scoring: faithfulness (answer vs contexts), answer relevance (answer vs query), and context precision/recall (contexts vs query & reference).

本插件为纯 Python 3.12 标准库实现的离线 RAG 三元组评测器，量化忠实度、回答相关性与上下文精确率/召回率，并提供证据对齐片段与批量诊断报表。

## Tools / 工具清单

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `score_rag_triad` | Scores a single `{query, contexts, answer, reference}` case on faithfulness, answer relevance, context precision, and context recall. | 对单条 RAG 样本计算忠实度、回答相关性、上下文精确率与召回率及证据跨度。 |
| `batch_score_triad` | Runs RAG triad scoring across a batch of test cases and reports macro averages plus weakest failure mode. | 批量评测多条 RAG 样本，输出宏平均分与最薄弱环节诊断。 |
| `find_evidence_spans` | Matches each answer sentence to the best-supporting context chunk with overlap scores and unsupported numbers. | 为回答中的每句话匹配支撑度最高的检索片段并标记无证据数字。 |
| `diagnose_failure_mode` | Classifies RAG failures as `retrieval_miss`, `context_noise`, `hallucination`, or `off_topic` with targeted fixes. | 将 RAG 失效归类为检索漏召回、上下文噪声、幻觉或答非所问并给出改进建议。 |

## CLI Usage / 命令行用法

```bash
python -m src.rag_eval_triad --list-tools
python -m src.rag_eval_triad --tool score_rag_triad --args '{"query":"What is revenue?","contexts":["Quarterly revenue reached 42 million."],"answer":"Revenue reached 42 million."}'
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
