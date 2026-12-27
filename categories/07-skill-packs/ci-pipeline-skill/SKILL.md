---
name: ci-pipeline-skill
description: Bilingual CI/CD speed and reliability review skill for auditing caching, sharding, hermeticity, artifact signing, flake quarantine, and deploy gates.
---

# CI/CD Speed & Reliability Review Skill / CI/CD 效率与可靠性评审技能包

## When to Use / 适用场景
- Speeding up slow PR pipelines, hardening supply-chain integrity, or reducing flaky-test CI noise.
- Reviewing production deploy gates before enabling continuous delivery.
- 在优化流水线耗时、治理偶现测试、加固制品签名与部署门禁时使用。

## Workflow / 标准评审流程
1. **Audit CI Speed / 审计流水线速度**: Call `audit_ci_speed` to check dependency caching, test sharding, parallel jobs, path filters, and p95 PR cycle time against budget.
2. **Audit Hermeticity & Signing / 审计可重现与签名**: Call `audit_hermeticity_signing` to confirm pinned deps/actions, ephemeral runners, least-privilege CI tokens, and signed provenance artifacts.
3. **Audit Flake Quarantine / 审计偶现测试隔离**: Call `audit_flake_quarantine` to track flake rate %, quarantine lane usage, owner tickets, and bounded retry caps.
4. **Audit Deploy Gates / 审计部署门禁**: Call `audit_deploy_gates` for required checks, post-deploy smoke tests, canary/rollback automation, and protected environments.
5. **Render Sign-Off Report / 输出评审报告**: Call `render_ci_review` to generate a Markdown review report (`READY`, `CONDITIONAL`, or `BLOCKED`).

## Review Rubric / 评审检查表
- [ ] **Fast feedback**: PR p95 <= 15m via dep caching, parallel stages, and test sharding.
- [ ] **Hermetic & signed**: Dependencies pinned, runners ephemeral, tokens least-privilege, release artifacts signed.
- [ ] **Flakes contained**: Flake rate <= 1.5%; offenders quarantined with owner and bounded SLA.
- [ ] **Protected deploys**: Required checks, automated smoke tests, and instant rollback gate production promotion.

## Example / 调用示例
```json
{
  "tool": "audit_ci_speed",
  "args": {
    "pr_p95_minutes": 11,
    "target_p95_minutes": 15,
    "dep_caching_enabled": true,
    "test_sharding_enabled": true,
    "parallel_jobs": true
  }
}
```
