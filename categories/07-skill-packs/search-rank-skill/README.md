# Search & Ranking Architecture Review Skill / 搜索与排序架构评审技能包

Offline search and ranking architecture review skill built with pure Python 3.12 stdlib and zero network calls.

基于纯 Python 3.12 标准库的离线搜索与排序架构评审技能包，零网络调用，覆盖召回精排漏斗、查询改写保护、冷启动策略、在线交叉 A/B 实验与延迟预算审计。

## Features / 核心特性
- **Funnel health audit**: Evaluate Recall@K, Precision@K, candidate shrinkage across stages, and zero-result rate.
- **Query rewriting & cold-start check**: Flag unguarded rewrites, exact-code mangling risks, and missing exploration/default priors.
- **Latency budget analyzer**: Sum sequential stage p95s against end-to-end SLA and check timeouts/degradation fallbacks.
- **Interleaving & A/B readiness**: Validate bot filtering, guardrail metrics, experiment duration, and rollback hooks.
- **Markdown sign-off report**: Combine all sections into a clear architecture review report.

## Tools / 工具列表
| Tool | Description |
| --- | --- |
| `audit_ranking_funnel` | Audit recall, precision, stage compression ratios, and zero-result rates. |
| `audit_query_and_coldstart` | Check query-rewrite safety guards and cold-start fallback/exploration controls. |
| `audit_latency_budget` | Compare sequential stage p95 latencies against end-to-end SLA budgets. |
| `evaluate_interleaving_readiness` | Validate online interleaving/AB experiment hygiene and guardrails. |
| `render_search_rank_review` | Render a Markdown search and ranking architecture review report. |

## CLI Usage / 命令行用法
```text
python -m src.search_rank_skill --list-tools
python -m src.search_rank_skill --tool audit_latency_budget --args '{"e2e_budget_ms":200,"stages":[{"name":"recall","p95_ms":60,"has_timeout":true,"has_fallback":true}]}'
```

## Python API / Python 调用示例
```python
from src.search_rank_skill import handle_tool

res = handle_tool(
    "audit_ranking_funnel",
    {"recall_at_k": 0.91, "precision_at_k": 0.42, "zero_result_rate_pct": 1.8, "stages": [{"name": "recall", "candidates": 1000}, {"name": "rank", "candidates": 100}, {"name": "rerank", "candidates": 20}]},
)
print(res["result"]["status"])
```

## License / 许可证
MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
