---
name: search-rank-skill
description: Bilingual search and ranking architecture review skill for auditing recall/precision funnels, query rewriting, cold-start strategies, online interleaving A/B tests, and latency budgets.
---

# Search & Ranking Architecture Review Skill / 搜索与排序架构评审技能包

## When to Use / 适用场景
- Reviewing a multi-stage search, catalog discovery, or recommendation ranking stack before production rollout.
- Diagnosing zero-result spikes, tail-latency regressions, cold-start starvation, or noisy online ranking experiments.
- 在多阶段搜索/推荐系统上线前评审召回精排漏斗、查询改写、冷启动机制、在线交叉实验与延迟预算。

## Workflow / 标准评审流程
1. **Audit Retrieval & Ranking Funnel / 审计召回精排漏斗**: Call `audit_ranking_funnel` to check Recall@K, Precision@K, funnel stage compression ratios, and zero-result rate.
2. **Audit Query Rewriting & Cold Start / 审计改写与冷启动**: Call `audit_query_and_coldstart` to confirm rewrite rollback guards, synonym curation, exploration slots, and new-item fallback signals.
3. **Audit Latency Budget / 审计延迟预算**: Call `audit_latency_budget` across parsing, retrieval, scoring, and reranking stages against the end-to-end p95 SLA with fallback timeouts.
4. **Evaluate Interleaving / A/B Readiness / 评估实验就绪度**: Call `evaluate_interleaving_readiness` to validate interleaving algorithm, bot filtering, guardrail metrics, and auto-rollback triggers.
5. **Render Sign-Off Report / 输出评审报告**: Call `render_search_rank_review` to generate a Markdown review report (`READY`, `CONDITIONAL`, or `BLOCKED`).

## Review Rubric / 评审检查表
- [ ] **Balanced funnel**: Retrieval stage delivers sufficient recall headroom (>= 0.85) before precision reranking narrows to top-K.
- [ ] **Safe query rewriting**: Rewrites fall back to original query when recall drops and never rewrite exact-match IDs/SKUs.
- [ ] **Cold-start protected**: New items/users receive default priors or bounded exploration slots.
- [ ] **Strict latency budget**: Sum of sequential stage p95s fits SLA with per-stage timeouts and graceful degradation.
- [ ] **Reliable online experiments**: Bot traffic stripped, guardrail metrics wired, and team-draft interleaving or A/B power validated.

## Example / 调用示例
```json
{
  "tool": "audit_latency_budget",
  "args": {
    "e2e_budget_ms": 200,
    "stages": [
      {"name": "query_parse", "p95_ms": 12, "has_timeout": true, "has_fallback": true},
      {"name": "bm25_vector_recall", "p95_ms": 65, "has_timeout": true, "has_fallback": true},
      {"name": "gbdt_rerank", "p95_ms": 55, "has_timeout": true, "has_fallback": true}
    ]
  }
}
```
