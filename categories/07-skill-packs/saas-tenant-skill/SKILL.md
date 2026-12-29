---
name: saas-tenant-skill
description: Bilingual multi-tenant SaaS isolation review skill for auditing pool/bridge/silo models, tenant-key RLS, noisy-neighbor quotas, per-tenant export/backup, and sign-off.
---

# Multi-Tenant SaaS Isolation Skill / 多租户 SaaS 隔离架构评审技能包

## When to Use / 适用场景
- Reviewing multi-tenant database schemas, caching keys, background queues, or billing tiers before launch.
- Assessing whether enterprise or regulated customers require bridge/silo isolation or row-level security.
- 在多租户 SaaS 架构评审、行级安全（RLS）核查、防吵闹邻居限流与单租户导出恢复测试前使用。

## Workflow / 标准评审流程
1. **Audit Isolation Model / 审计隔离模型**: Call `audit_isolation_model` to validate `pool`, `bridge`, or `silo` fit, tenant-key RLS enforcement, cache/queue namespace isolation, and cross-tenant integration tests.
2. **Audit Noisy-Neighbor Quotas / 审计配额公平性**: Call `audit_noisy_neighbor_quotas` to check per-tenant API rate caps, concurrency limits, storage ceilings, and fair queue scheduling.
3. **Audit Tenant Lifecycle / 审计租户生命周期**: Call `audit_tenant_lifecycle` to verify automated onboarding, self-service data export, single-tenant backup restore, and deletion SLA.
4. **Build Checklist / 生成定制清单**: Call `build_tenant_checklist` tailored to `pool`, `bridge`, or `silo`.
5. **Render Sign-Off Report / 输出评审报告**: Call `render_tenant_review` to emit a Markdown review report (`READY`, `CONDITIONAL`, or `BLOCKED`).

## Review Rubric / 评审检查表
- [ ] **Defense in depth**: Pooled tables enforce DB Row-Level Security (RLS) plus scoped cache keys and queue attributes.
- [ ] **Isolation verified**: Automated cross-tenant negative tests run in CI.
- [ ] **Noisy-neighbor protected**: Per-tenant rate, concurrency, and storage quotas prevent one tenant starving others.
- [ ] **Single-tenant recoverability**: Ability to export, restore, or delete a single tenant without impacting peers.

## Example / 调用示例
```json
{
  "tool": "audit_isolation_model",
  "args": {
    "model": "pool",
    "rls_enabled": true,
    "cache_key_tenant_scoped": true,
    "queue_tenant_scoped": true,
    "cross_tenant_tests_in_ci": true,
    "regulated_tier": false
  }
}
```
