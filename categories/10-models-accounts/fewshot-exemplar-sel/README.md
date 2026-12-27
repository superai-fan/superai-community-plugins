# Few-Shot Exemplar Selector / 少样本示例选择器

Pure-Python 3.12 stdlib dynamic few-shot exemplar selector combining BM25 relevance, Maximal Marginal Relevance (MMR) diversity, and label-balance constraints under strict token budgets.
纯 Python 3.12 标准库动态少样本示例选择器，结合 BM25 相关性、MMR 多样性与标签均衡约束，在严格 Token 预算内选出最佳示例并输出格式化提示词块。

- Homepage: <https://superai.fan/plugins/fewshot-exemplar-sel>
- License: MIT

## Features / 核心功能

- **BM25 Relevance Ranking**: Tokenizes English and CJK text for pure-stdlib BM25 scoring of candidate input/output exemplars.
  **BM25 相关性打分**：支持中英文分词并计算候选示例与目标查询的 BM25 相关性。
- **MMR Diversity Re-Ranking**: Balances relevance against pairwise Jaccard redundancy using tunable `lambda_mmr`.
  **MMR 多样性重排**：通过可调 `lambda_mmr` 在相关性与去重多样性之间取得平衡。
- **Label Balance & Budget Caps**: Enforces optional `max_per_label` quotas and strict `max_tokens` budgets with transparent exclusion reasons.
  **标签均衡与 Token 上限**：支持每标签最大数量限制及严格 Token 预算，并记录未入选原因。
- **Prompt Formatting**: Emits ready-to-use `plain`, `xml`, or `messages` few-shot blocks.
  **提示词格式化**：支持输出 `plain`、`xml` 与 `messages` 三种格式。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `select_exemplars` | Select diverse, relevant, label-balanced exemplars under a token budget with score breakdowns. |
| `score_bm25` | Score candidate exemplars against a query using BM25 only. |
| `check_label_balance` | Audit label distribution and entropy of a candidate or selected exemplar pool. |
| `format_fewshot_block` | Format selected exemplars as `plain`, `xml`, or `messages` prompt content. |
| `audit_redundancy` | Find near-duplicate candidate exemplars via pairwise Jaccard similarity. |

## CLI Usage / 命令行用法

```bash
python -m src.fewshot_exemplar_sel --list-tools
python -m src.fewshot_exemplar_sel --tool select_exemplars --args '{"query": "billing refund", "k": 2, "exemplars": [{"id": "e1", "input": "request billing refund", "output": "refund_ticket", "label": "billing"}, {"id": "e2", "input": "reset login", "output": "auth_reset", "label": "auth"}]}'
```

## Python API Example / Python 调用示例

```python
from src.fewshot_exemplar_sel import handle_tool

out = handle_tool(
    "select_exemplars",
    {
        "query": "payment failed",
        "k": 2,
        "exemplars": [
            {"id": "1", "input": "card payment failed", "output": "billing", "label": "billing"},
            {"id": "2", "input": "invoice download error", "output": "invoice", "label": "billing"},
        ],
    },
)
print(out["ok"], out["result"]["selected_ids"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
