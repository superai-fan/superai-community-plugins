---
name: pr-review-checklist
description: Code-review rubric and PR checklist skill for evaluating scope, test ratio, change risk, breaking changes, and rollout notes; flagging missing checklist items; scoring reviewer readiness; and generating structured review comment templates. / 代码评审与 PR 检查清单技能包，涵盖改动规模、风险评级、说明完整度、就绪评分与评审评语模板。
---

# PR Review Checklist Skill / 代码评审清单技能包

Use this skill to standardize pull-request preparation and constructive peer code reviews across engineering teams.
在提交 Pull Request 自检或开展团队代码评审（Code Review）时使用本技能，提高评审质量与效率。

## Review Principles / 评审原则

1. **Small, Focused Diffs / 小而聚焦的改动**: Target <= 400 net lines changed per PR when possible; split refactors from behavior changes.
2. **Evidence & Intent First / 意图与证据清晰**: Every PR explains *why*, *what changed*, *how it was tested*, and *how to roll back*.
3. **Separate Blockers from Nits / 区分阻塞与建议**: Label comments clearly (`[blocking]`, `[suggestion]`, `[nit]`, `[question]`).
4. **Risk-Proportional Rigor / 按风险分级审查**: Changes touching auth, billing, schema migrations, or infra require stricter review and more than one reviewer.

## Recommended Workflow / 推荐工作流

1. **Evaluate Scope (`evaluate_pr_scope`)**: Measure diff size (`xs`-`xl`), churn, mixed directory concerns, and split recommendations.
2. **Audit PR Description (`audit_pr_body`)**: Check for summary, motivation, test plan, breaking-change note, rollout/rollback note, and open checkboxes.
3. **Assess Change Risk (`assess_pr_risk`)**: Detect sensitive paths, evaluate test-to-source ratio, and recommend reviewer count.
4. **Score Readiness (`score_readiness`)**: Compute a 0-100 reviewer readiness score (`A`-`D`) and verdict (`ready_for_review`, `needs_author_prep`, `split_recommended`).
5. **Emit Review Template (`render_review_comment`)**: Generate a structured, respectful Markdown review comment ready to post.

## PR Size Rubric / PR 规模参考

| Size | Lines Changed | Guidance |
| --- | --- | --- |
| `xs` | <= 50 | Fast single-pass review |
| `s` | 51-200 | Ideal target size |
| `m` | 201-400 | Healthy upper bound |
| `l` | 401-800 | Consider splitting if unrelated |
| `xl` | > 800 | Recommend splitting before deep review |

## Example / 示例

```python
from src.pr_review_checklist import handle_tool

out = handle_tool(
    "score_readiness",
    {
        "files": ["src/billing/charge.py", "tests/test_charge.py"],
        "lines_added": 120,
        "lines_deleted": 30,
        "body": "## Summary\nFix rounding.\n## Test Plan\nAdded unit tests.\n## Rollout\nFeature flag rollback.",
    },
)
print(out["result"]["verdict"], out["result"]["score"])
```

## Anti-Patterns to Avoid / 应避免的反模式

- Reviewing 1,500-line mixed feature + formatting diffs in one sitting.
- Merging breaking API/schema changes without explicit migration or rollback notes.
- Leaving ambiguous comments without clarifying whether they block approval.
