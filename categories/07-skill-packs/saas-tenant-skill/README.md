# Multi-Tenant SaaS Isolation Skill / 多租户 SaaS 隔离架构评审技能包

Offline multi-tenant SaaS isolation review skill built with pure Python 3.12 stdlib and zero network calls.

基于纯 Python 3.12 标准库的离线多租户 SaaS 隔离架构评审技能包，零网络调用，覆盖池化/桥接/独享模型、行级安全（RLS）、吵闹邻居配额、单租户导出备份恢复及签核报告。

## Features / 核心特性
- **Isolation model auditor**: Validate `pool`/`bridge`/`silo` suitability, RLS enforcement, cache/queue scoping, and CI negative tests.
- **Noisy-neighbor quota check**: Audit per-tenant rate, concurrency, storage quotas, and fair-share job scheduling.
- **Tenant lifecycle auditor**: Verify automated onboarding, export format, single-tenant restore, and offboarding erasure SLAs.
- **Tailored checklist**: Emit checklists for `pool`, `bridge`, or `silo` deployments.
- **Markdown sign-off report**: Combine all sections into a clear isolation review report.

## Tools / 工具列表
| Tool | Description |
| --- | --- |
| `audit_isolation_model` | Audit pool/bridge/silo fit, RLS, cache/queue scoping, and CI isolation tests. |
| `audit_noisy_neighbor_quotas` | Check per-tenant API, concurrency, storage quotas, and queue fairness. |
| `audit_tenant_lifecycle` | Verify tenant onboarding, export, selective restore, and deletion SLAs. |
| `build_tenant_checklist` | Generate a tailored isolation checklist for pool, bridge, or silo models. |
| `render_tenant_review` | Render a Markdown multi-tenant SaaS isolation review report. |

## CLI Usage / 命令行用法
```text
python -m src.saas_tenant_skill --list-tools
python -m src.saas_tenant_skill --tool audit_isolation_model --args '{"model":"pool","rls_enabled":true,"cache_key_tenant_scoped":true,"queue_tenant_scoped":true,"cross_tenant_tests_in_ci":true}'
```

## Python API / Python 调用示例
```python
from src.saas_tenant_skill import handle_tool

res = handle_tool(
    "audit_noisy_neighbor_quotas",
    {"per_tenant_rate_limit": True, "per_tenant_concurrency_cap": True, "per_tenant_storage_quota": True, "fair_queue_scheduling": True},
)
print(res["result"]["status"])
```

## License / 许可证
MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
