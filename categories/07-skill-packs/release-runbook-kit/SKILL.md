---
name: release-runbook-kit
description: Production release checklist and rollback runbook skill: generate pre-flight, canary, promote, and rollback checklists; verify SLO bake gates and owner sign-offs; score blast radius; and render Markdown release runbooks. / 生产发布清单与回滚手册技能包，支持预检/灰度/全量/回滚清单、SLO 门禁校验、签字审计、爆炸半径评分与 Markdown 手册导出。
---

# Release Runbook Kit / 发布清单与回滚手册技能包

Use this skill whenever preparing, gating, promoting, or rolling back a **production release**, config rollout, or infrastructure change.
当准备、审批、灰度推进或回滚**生产发布、配置变更或基础设施调整**时使用本技能。

## Safety Principles / 安全原则

1. **Small Steps, Fast Revert**: Always expose changes progressively via canary stages and confirm rollback speed before shifting traffic.
2. **Objective SLO Gates**: Promote only when error rate, latency (p95/p99), saturation, and bake duration pass predefined thresholds.
3. **Clear Ownership & Segregation**: Require named sign-offs scaled by service tier, flagging missing approvals and self-approvals.
4. **Explicit Abort Criteria**: Write down exact rollback triggers before the release window opens.

## Recommended Workflow / 推荐工作流

1. **Score Blast Radius (`compute_blast_radius`)**: Quantify risk from service tier, traffic scope, region count, dependent services, DB migration presence, feature flags, and rollback time to choose a safe canary ramp.
2. **Generate Checklists (`build_checklists`)**: Produce tailored `pre_flight`, `canary`, `promote`, and `rollback` checklists based on change type and tier.
3. **Audit Sign-Offs (`audit_signoffs`)**: Confirm required approvals (`release_owner`, `oncall_sre`, `qa_verifier`, plus `security_reviewer` for `tier0`/`tier1` and `dba` for schema migrations) and flag conflicts of interest.
4. **Verify SLO Bake Gates (`verify_slo_gates`)**: Evaluate live/canary metrics against thresholds and emit `promote`, `hold`, or `rollback`.
5. **Export Runbook (`render_release_runbook`)**: Render a complete, shareable Markdown production release and rollback runbook.

## Canary Ramp Guidance / 灰度节奏建议

| Blast Radius | Recommended Traffic Ramp | Minimum Bake |
| --- | --- | --- |
| `contained` (0-29) | 10% -> 50% -> 100% | 10 min / stage |
| `moderate` (30-54) | 5% -> 25% -> 50% -> 100% | 15 min / stage |
| `wide` (55-79) | 1% -> 5% -> 25% -> 50% -> 100% | 20 min / stage |
| `critical` (80-100) | Shadow -> 1% -> 5% -> 10% -> 25% -> 50% -> 100% | 30 min / stage |

## Example / 示例

```python
from src.release_runbook_kit import handle_tool

gates = handle_tool(
    "verify_slo_gates",
    {
        "metrics": {"error_rate_pct": 0.08, "p95_latency_ms": 140, "p99_latency_ms": 310, "bake_minutes": 20},
        "thresholds": {"max_error_rate_pct": 0.2, "max_p95_ms": 200, "max_p99_ms": 400, "min_bake_minutes": 15},
    },
)
print(gates["result"]["decision"])
```

## Anti-Patterns to Avoid / 应避免的反模式

- Promoting past canary without waiting the minimum bake window.
- Allowing the change requester to self-approve tier0/tier1 production releases.
- Leaving rollback steps undocumented until an incident begins.
