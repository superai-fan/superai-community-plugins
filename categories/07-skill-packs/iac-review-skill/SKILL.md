---
name: iac-review-skill
description: Infrastructure-as-Code PR review skill: audit state drift, blast radius, immutable image/module pins, encryption and backup settings, tagging hygiene, and rollback plans with sign-off checklists. / 基础设施即代码（IaC）PR 评审技能包。
---

# IaC PR Review Skill / IaC 变更评审技能包

Use this skill when reviewing **Infrastructure-as-Code (IaC)** pull requests and plan outputs before applying changes to `staging` or `prod`.
在评审 **IaC 变更 PR 与执行计划（Plan）**、评估销毁/重建影响及回滚预案时使用本技能。

## Review Principles / 评审原则

1. **Zero Surprise Destroys / 严控销毁与重建**: Treat any resource `destroy` or `replace` in `prod` as high risk requiring explicit backup confirmation.
2. **Pin Everything / 全链路锁定版本**: Lock module refs, providers, and container images to immutable tags or digests.
3. **Reconcile Drift First / 先消漂移再变更**: Resolve detected state drift before applying unrelated infra edits.
4. **Encryption, Backup & Rollback / 加密备份与回滚**: Verify storage encryption, snapshot protection, required tags, and documented rollback steps.

## Recommended Workflow / 推荐工作流

1. **Compute Blast Radius (`compute_iac_blast_radius`)**: Classify impact from adds, changes, destroys, replaces, and environment tier.
2. **Audit Module Pins (`audit_module_pins`)**: Catch floating branches (`main`/`master`), `:latest`, or unpinned module versions.
3. **Audit Plan (`audit_iac_plan`)**: Evaluate state drift, encryption, backup, tagging, rollback, and module pinning together.
4. **Build Checklist (`build_iac_checklist`)**: Generate an environment-scaled IaC review checklist.
5. **Emit Sign-Off (`render_iac_signoff`)**: Render a crisp Markdown IaC PR sign-off report.

## Example / 示例

```python
from src.iac_review_skill import handle_tool

out = handle_tool(
    "audit_iac_plan",
    {
        "plan": {
            "environment": "prod",
            "adds": 2,
            "changes": 1,
            "destroys": 0,
            "replaces": 0,
            "modules": [{"name": "vpc", "ref": "v5.1.0"}],
            "encrypted_storage": True,
            "backup_enabled": True,
            "tags_complete": True,
            "rollback_documented": True,
        }
    },
)
print(out["result"]["decision"], out["result"]["score"])
```
