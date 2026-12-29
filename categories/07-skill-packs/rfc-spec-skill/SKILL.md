---
name: rfc-spec-skill
description: Technical RFC and Design Doc workflow skill: scaffold structured RFCs with context, goals, non-goals, alternatives, rollout, and security; lint completeness; track open questions; score review readiness; and build decision summary tables. / 技术 RFC 与设计文档技能包，支持模板生成、完整度检查、待决问题跟踪、评审就绪评分与决策汇总表生成。
---

# Technical RFC Spec Skill / 技术 RFC 方案技能包

Use this skill when authoring, reviewing, or tracking engineering **RFCs** and **Technical Design Docs** prior to implementation.
当研发团队在编码前起草、评审或汇总 **技术 RFC / 设计文档（Design Doc）** 时使用本技能。

## Lifecycle / 生命周期

```text
draft -> in_review -> approved | rejected
approved -> superseded
```

## Recommended Workflow / 推荐工作流

1. **Scaffold RFC (`create_rfc`)**: Generate a numbered `RFC-XXXX` document containing YAML frontmatter, Context, Goals, Non-Goals, Proposed Design, Alternatives Considered (table), Rollout & Rollback, Security & Privacy, Observability, and Open Questions.
2. **Lint Completeness (`lint_rfc`)**: Verify required sections, metadata validity, TBD/TODO density, non-goals clarity, security/rollback coverage, and alternatives comparison.
3. **Track Open Questions (`track_open_questions`)**: Extract unresolved (`- [ ]`) vs resolved (`- [x]`) questions, detect unowned items, and highlight blockers before approval.
4. **Score Readiness (`score_readiness`)**: Compute a 0-100 review readiness score (`A`-`D`) and verdict (`ready_for_approval`, `needs_revision`, or `draft_incomplete`) with concrete next steps.
5. **Summarize Portfolio (`build_decision_summary`)**: Build a Markdown decision summary table across multiple RFCs with status counts and pending open questions.

## Review Readiness Checklist / 评审就绪清单

- [ ] Sequential RFC ID, title, status, ISO date, authors, and reviewers present.
- [ ] Context quantifies the problem, constraints, and why action is needed now.
- [ ] Both **Goals** and explicit **Non-Goals** are defined to keep scope bounded.
- [ ] At least 2 alternatives considered with clear pros/cons and trade-offs.
- [ ] Rollout plan covers progressive exposure, monitoring signals, and rollback trigger.
- [ ] Security & Privacy section evaluates auth, data handling, and least privilege.
- [ ] Zero unresolved blocking Open Questions remain before moving to `approved`.
- [ ] Zero stray `TBD` / `TODO` placeholders in normative design sections.

## Example / 示例

```python
from src.rfc_spec_skill import handle_tool

doc = handle_tool(
    "create_rfc",
    {
        "title": "Streaming export worker queue",
        "number": 12,
        "authors": ["@data-eng"],
        "reviewers": ["@sre-lead"],
        "goals": ["Support 10M-row exports without worker OOMs"],
        "non_goals": ["Real-time BI dashboarding"],
    },
)
readiness = handle_tool("score_readiness", {"content": doc["result"]["markdown"]})
print(readiness["result"]["verdict"], readiness["result"]["score"])
```

## Anti-Patterns to Avoid / 应避免的反模式

- Jumping straight to an API or schema sketch without documenting goals and non-goals.
- Listing only one option with straw-man alternatives.
- Approving an RFC while critical security or rollback open questions remain unresolved.
