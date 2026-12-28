---
name: monorepo-arch-kit
description: Monorepo package-boundary and build-ownership review skill: validate CODEOWNERS coverage, layer dependency rules, shared-library blast radius, and affected-target CI rules. / Monorepo 包边界与构建权属评审技能包。
---

# Monorepo Architecture Skill Kit / Monorepo 架构评审技能包

Use this skill when auditing **monorepo package boundaries**, enforcing layer dependency directions, validating `CODEOWNERS`, or tuning affected-target CI builds.
在评审 **Monorepo 包边界**、校验分层依赖规则、维护 `CODEOWNERS` 或优化增量 CI 时使用本技能。

## Governance Principles / 治理原则

1. **Every Package Has an Owner / 包必有归属**: Zero unowned packages or apps; avoid relying solely on a catch-all `*` rule.
2. **One-Way Layer Flow / 单向分层依赖**: Higher layers (`app`, `feature`) may depend on lower layers (`domain`, `shared`), never the reverse.
3. **Contain Shared-Lib Blast Radius / 控制共享库爆炸半径**: Keep core shared libraries narrow, stable, and versioned so routine edits do not rebuild 100% of the repo.
4. **Affected-Only CI with Safe Fallback / 精准增量构建与兜底**: Scope PR builds to affected targets, while triggering full verification on root toolchain changes.

## Recommended Workflow / 推荐工作流

1. **Audit CODEOWNERS (`audit_codeowners`)**: Verify every package path resolves to an owner handle and flag duplicate/missing rules.
2. **Check Layer Boundaries (`check_layer_boundaries`)**: Catch upward or forbidden cross-layer imports across packages.
3. **Compute Blast Radius (`compute_blast_radius`)**: Trace reverse dependencies from changed packages to list all impacted downstream targets.
4. **Audit Affected CI (`audit_affected_ci`)**: Verify affected-target scoping, cache keys, concurrency caps, and root-config full-run fallback.
5. **Render Report (`render_boundary_report`)**: Emit a crisp Markdown monorepo architecture review report.

## Example / 示例

```python
from src.monorepo_arch_kit import handle_tool

out = handle_tool(
    "compute_blast_radius",
    {
        "changed": ["shared-utils"],
        "graph": {"app-web": ["feat-auth"], "feat-auth": ["shared-utils"], "shared-utils": []},
    },
)
print(out["result"]["affected_packages"])
```
