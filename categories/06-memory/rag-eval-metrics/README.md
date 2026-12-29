# RAG Eval Metrics / RAG 检索与忠实度评估套件

Pure-Python 3.12 stdlib evaluation suite for RAG retrieval rankings and lexical grounding faithfulness.
纯 Python 3.12 标准库离线 RAG 检索排序指标与答案忠实度评估套件。

- Homepage: <https://superai.fan/plugins/rag-eval-metrics>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Ranking Metrics Suite**: Computes `Precision@K`, `Recall@K`, `HitRate@K`, `MRR`, `NDCG@K` (supporting graded relevance), and `MAP` across arbitrary query sets.
  **排序指标全家桶**：计算 Precision@K、Recall@K、HitRate@K、MRR、分级 NDCG@K 与 MAP。
- **Lexical Grounding / Faithfulness**: Scores answer sentence support against retrieved contexts using EN+CJK bigram precision/coverage and flags unsupported claims.
  **词汇忠实度评估**：按句评估生成答案在检索上下文中的词项与双字覆盖率，并标记无依据陈述。
- **Multi-K Curve**: Evaluates ranking metrics across a list of `K` cutoffs (e.g. `[1, 3, 5, 10]`) to plot recall/precision trade-offs.
  **多截断 K 曲线**：一次评估多个 K 值以观察召回率与精确率变化。
- **A/B Run Comparison**: Compares baseline vs candidate retrieval runs with per-metric deltas, per-query win/tie/loss counts, and worst regressions.
  **双实验对比分析**：输出指标增量、逐查询胜平负统计与最差回退查询清单。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `score_retrieval` | Compute Precision@K, Recall@K, HitRate@K, MRR, NDCG@K, and MAP for a run. |
| `score_faithfulness` | Score lexical grounding/overlap between an answer and retrieved context passages. |
| `compare_runs` | Compare baseline vs candidate retrieval runs with deltas and win/tie/loss summary. |
| `multi_k_report` | Evaluate retrieval metrics across multiple K cutoffs. |
| `diagnose_failures` | Identify queries that missed relevant docs or suffered poor first-hit rank. |

## CLI Usage / 命令行用法

```bash
python -m src.rag_eval_metrics --list-tools
python -m src.rag_eval_metrics --tool score_faithfulness --args '{"answer": "BM25 uses IDF weights.", "contexts": ["BM25 scores documents using TF and IDF weights."]}'
```

## Python API Example / Python 调用示例

```python
from src.rag_eval_metrics import handle_tool

queries = [{"query_id": "q1", "retrieved": ["d1", "d2"], "relevant": ["d2"]}]
out = handle_tool("score_retrieval", {"queries": queries, "k": 2})
print(out["ok"], out["result"]["mrr"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
