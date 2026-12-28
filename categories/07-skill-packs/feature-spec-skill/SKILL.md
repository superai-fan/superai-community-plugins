---
name: feature-spec-skill
description: Feature specification and Gherkin acceptance-criteria skill: scaffold PRD/feature specs, validate Given/When/Then scenarios, check metrics/rollout/non-goals completeness, and score engineering readiness. / 需求规格与 Gherkin 验收标准技能包。
---

# Feature Spec & Gherkin Skill / 需求规格与验收技能包

Use this skill to author, validate, and gate **PRDs / feature specifications** with crisp **Gherkin (`Given`/`When`/`Then`)** acceptance criteria before engineering kickoff.
在研发启动前撰写、评审与校验 **PRD / 需求规格与 Gherkin 验收标准**时使用本技能。

## Quality Principles / 质量原则

1. **Outcome Before Solution / 先明目标再谈方案**: State the user problem, measurable success metrics, and explicit **Non-Goals**.
2. **Testable Gherkin Criteria / 可测试验收场景**: Every scenario includes concrete `Given` (precondition), `When` (action), and `Then` (observable assertion) clauses.
3. **Avoid Vague Phrases / 避免空泛表述**: Replace `"works correctly"` or `"handles errors properly"` with exact statuses, messages, or state transitions.
4. **Ship Safely / 安全上线**: Specify rollout plan, feature flag, and rollback trigger before moving to `ready_for_build`.

## Recommended Workflow / 推荐工作流

1. **Scaffold Spec (`create_feature_spec`)**: Build a structured feature specification with goals, non-goals, Gherkin scenarios, metrics, and rollout plan.
2. **Validate Gherkin (`validate_gherkin`)**: Check every scenario has `Given`, `When`, and `Then` and flag vague assertions.
3. **Audit Spec (`audit_feature_spec`)**: Check required sections and placeholder (`TBD`/`TODO`) count.
4. **Score Readiness (`score_eng_readiness`)**: Compute a 0-100 score (`A`-`D`) and verdict (`ready_for_build` / `needs_clarification` / `draft`).
5. **Emit QA Matrix (`render_acceptance_matrix`)**: Convert scenarios into a clean Markdown acceptance-test traceability table.

## Example / 示例

```python
from src.feature_spec_skill import handle_tool

out = handle_tool(
    "validate_gherkin",
    {"text": "Scenario: Successful export\n  Given an authenticated analyst\n  When they export orders\n  Then a CSV download starts within 5s\n"},
)
print(out["result"]["valid"], out["result"]["scenario_count"])
```
