---
name: release-train-kit
description: Bilingual release-train coordination skill for validating cut dates, freeze exceptions, cherry-pick gates, bake criteria, and go/no-go stakeholder checklists.
---

# Release-Train Coordination Kit / 发布列车协同治理技能包

## When to Use / 适用场景
- Coordinating weekly/bi-weekly release trains across multiple engineering squads.
- Running Go/No-Go meetings, evaluating freeze exceptions, or auditing late cherry-picks.
- 在周期性发布列车（Release Train）切分支、代码冻结审批、Cherry-Pick 门禁与 Go/No-Go 评审时使用。

## Workflow / 标准协同流程
1. **Validate Train Schedule / 核验列车排期**: Call `validate_train_schedule` to ensure chronological milestones (`branch_cut` -> `code_freeze` -> `canary_start` -> `ga_launch`) and sufficient bake duration.
2. **Audit Cherry-Picks / 审计 Cherry-Pick**: Call `audit_cherry_picks` to enforce ticket references, approver sign-off, test pass status, risk classification, and freeze-exception justification.
3. **Evaluate Bake Criteria / 评估灰度观察指标**: Call `evaluate_bake_criteria` against soak hours, crash-free rate, error rate, p95 latency regression, and open Sev1/Sev2 defects.
4. **Check Stakeholder Sign-Offs / 核验干系人签核**: Call `check_go_nogo_signoffs` across Engineering, QA, SRE, Security, Product, and Support.
5. **Render Train Brief / 输出发布简报**: Call `render_train_brief` to emit a Markdown Go/No-Go briefing packet.

## Review Rubric / 评审检查表
- [ ] **Chronological schedule with buffer**: Minimum bake window between canary start and GA respected.
- [ ] **Disciplined cherry-picks**: Every post-freeze patch carries a ticket ID, release-manager approval, passing tests, and risk tag.
- [ ] **Green bake metrics**: Zero open Sev1/Sev2 regressions, crash-free >= 99.9%, latency delta within tolerance.
- [ ] **Explicit Go/No-Go sign-off**: All required teams recorded `approved` (or documented `waived` with owner).

## Example / 调用示例
```json
{
  "tool": "evaluate_bake_criteria",
  "args": {
    "soak_hours": 36,
    "min_soak_hours": 24,
    "crash_free_pct": 99.95,
    "error_rate_pct": 0.12,
    "p95_latency_delta_pct": 3.5,
    "open_sev1": 0,
    "open_sev2": 0
  }
}
```
