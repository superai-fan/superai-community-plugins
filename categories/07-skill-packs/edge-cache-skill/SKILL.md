---
name: edge-cache-skill
description: Bilingual CDN and edge-caching architecture review skill for auditing cache keys, TTL/stale-while-revalidate policies, stampede protection, purge strategies, and hit-ratio targets.
---

# CDN & Edge Caching Review Skill / CDN 与边缘缓存架构评审技能包

## When to Use / 适用场景
- Before placing a public API, storefront, or media workload behind a CDN or edge cache.
- When diagnosing low cache hit ratios, origin spikes, stale-content bugs, or unsafe `Set-Cookie` leaks.
- 在上线 CDN/边缘缓存、排查低命中率、回源尖峰或缓存污染风险时，执行标准化架构评审。

## Workflow / 标准评审流程
1. **Audit Cache Keys / 审计缓存键**: Call `audit_cache_keys` to flag noisy query parameters (`utm_*`, `fbclid`, `ts`, `_`), auth/session leakage (`cookie`, `authorization`), and missing normalization.
2. **Evaluate TTL & SWR / 评估 TTL 与 SWR 策略**: Call `evaluate_ttl_policy` to verify `s-maxage`, `stale-while-revalidate`, `stale-if-error`, origin shield usage, and projected edge hit ratio against target.
3. **Check Stampede Protection / 检查击穿防护**: Call `check_stampede_protection` to validate origin coalescing (singleflight), TTL jitter, soft expiry, and fallback behavior under peak traffic.
4. **Audit Purge Strategy / 审计失效与刷新策略**: Call `audit_purge_strategy` to confirm surrogate-key/tag invalidation, bounded blast radius, propagation SLA, and avoidance of wildcard flushes on hot routes.
5. **Render Review Report / 输出评审报告**: Call `render_edge_cache_review` to generate a Markdown sign-off report with `READY`, `CONDITIONAL`, or `BLOCKED` status.

## Review Rubric / 评审检查表
- [ ] **Safe cache keys**: No personalized headers (`Authorization`, un-scoped `Cookie`) or tracking query params included in shared edge cache keys.
- [ ] **Resilient freshness headers**: Explicit `s-maxage`, `stale-while-revalidate`, and `stale-if-error` set on cacheable GET routes.
- [ ] **Stampede guarded**: Request coalescing / singleflight and TTL jitter enabled for high-traffic keys.
- [ ] **Targeted invalidation**: Surrogate keys or versioned URLs replace frequent global/prefix purges.
- [ ] **No private response leaks**: Authenticated/PII responses carry `private` or `no-store`.

## Example / 调用示例
```json
{
  "tool": "audit_cache_keys",
  "args": {
    "routes": [
      {
        "path": "/catalog/items",
        "key_headers": ["Accept-Encoding"],
        "key_query_params": ["category", "utm_source", "page"],
        "sort_query_params": true,
        "contains_pii": false
      }
    ]
  }
}
```
