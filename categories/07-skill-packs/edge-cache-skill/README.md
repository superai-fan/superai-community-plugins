# CDN & Edge Caching Review Skill / CDN 与边缘缓存架构评审技能包

Offline CDN and edge-caching architecture review skill built with pure Python 3.12 stdlib and zero network calls.

基于纯 Python 3.12 标准库的离线 CDN 与边缘缓存架构评审技能包，零网络调用，覆盖缓存键审计、TTL 与 stale-while-revalidate 评估、击穿防护检查、刷新失效策略及命中率报告。

## Features / 核心特性
- **Cache-key hygiene audit**: Detect noisy tracking params, un-scoped `Cookie`/`Authorization` headers, unsorted query params, and PII caching traps.
- **TTL & SWR evaluator**: Validate `s-maxage`, `stale-while-revalidate`, `stale-if-error`, origin shield coverage, and estimated hit ratio vs target.
- **Stampede protection checker**: Score singleflight coalescing, TTL jitter, soft expiry, and origin fallback resilience.
- **Purge strategy auditor**: Catch global/wildcard purge anti-patterns and validate surrogate-key invalidation SLAs.
- **Markdown sign-off report**: Combine all checks into a gate-scored architecture review.

## Tools / 工具列表
| Tool | Description |
| --- | --- |
| `audit_cache_keys` | Audit route cache keys for noise, cardinality explosions, and personalization leaks. |
| `evaluate_ttl_policy` | Evaluate TTL, SWR, SIE, origin shield, and hit-ratio targets. |
| `check_stampede_protection` | Verify coalescing, jitter, soft expiry, and fallback protections against origin spikes. |
| `audit_purge_strategy` | Audit invalidation mechanisms, surrogate keys, blast radius, and purge SLAs. |
| `render_edge_cache_review` | Render a Markdown CDN/edge-caching architecture review report. |

## CLI Usage / 命令行用法
```text
python -m src.edge_cache_skill --list-tools
python -m src.edge_cache_skill --tool evaluate_ttl_policy --args '{"routes":[{"path":"/api/feed","s_maxage":60,"swr":300,"sie":600,"target_hit_ratio":0.9,"observed_hit_ratio":0.92,"origin_shield":true}]}'
```

## Python API / Python 调用示例
```python
from src.edge_cache_skill import handle_tool

res = handle_tool(
    "audit_cache_keys",
    {"routes": [{"path": "/assets", "key_headers": ["Accept-Encoding"], "key_query_params": ["v"], "sort_query_params": True}]},
)
print(res["result"]["status"])
```

## License / 许可证
MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
