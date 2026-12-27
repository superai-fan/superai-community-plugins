---
name: cache-inval-skill
description: Bilingual distributed caching architecture review skill for auditing cache-aside/write-through/write-behind patterns, thundering-herd locks, negative caching, TTL jitter, and key versioning.
---

# Distributed Cache Invalidation Skill / 分布式缓存架构与失效评审技能包

## When to Use / 适用场景
- Designing Redis/Memcached/local-L1 caching layers or debugging cache avalanche, breakdown, and penetration incidents.
- Planning zero-downtime cache schema migrations using versioned key namespaces.
- 在设计分布式缓存读写模式、防雪崩/击穿/穿透保护与键版本升级方案时使用。

## Workflow / 标准评审流程
1. **Audit Cache Pattern / 审计读写模式**: Call `audit_cache_pattern` to match pattern (`cache_aside`, `write_through`, `write_behind`, `read_through`) against durability and consistency requirements.
2. **Audit Herd & Negative Caching / 审计防惊群与负缓存**: Call `audit_herd_and_negative` to verify distributed locks/singleflight, short negative-cache TTLs, optional Bloom filters, and lease timeouts.
3. **Audit Key Versioning & TTL Jitter / 审计键版本与抖动**: Call `audit_key_versioning_ttl` to confirm namespace prefix, schema version (`v1`, `v2`), tenant isolation, and TTL jitter >= 10%.
4. **Size Memory Footprint / 估算内存容量**: Call `compute_cache_sizing` with entry count, payload bytes, metadata overhead, and eviction headroom.
5. **Render Sign-Off Report / 输出评审报告**: Call `render_cache_review` to emit a Markdown review report (`READY`, `CONDITIONAL`, or `BLOCKED`).

## Review Rubric / 评审检查表
- [ ] **Right pattern for durability**: Avoid `write_behind` for non-loss-tolerant data (payments, ledger, auth).
- [ ] **Thundering-herd safe**: Hot keys use singleflight/distributed lock with bounded lease or probabilistic early refresh.
- [ ] **Penetration guarded**: Short TTL negative caching (30–120s) or Bloom filter protects DB from missing-key floods.
- [ ] **Versioned & jittered keys**: Keys include tenant/service prefix + version tag and apply random TTL jitter to avoid simultaneous expiry.

## Example / 调用示例
```json
{
  "tool": "audit_key_versioning_ttl",
  "args": {
    "keys": [
      {
        "pattern": "billing:v2:tenant:{tenant_id}:plan",
        "ttl_sec": 300,
        "jitter_pct": 15,
        "tenant_scoped": true,
        "has_version_tag": true
      }
    ]
  }
}
```
