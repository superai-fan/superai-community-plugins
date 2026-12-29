# PR Review Checklist Skill / 代码评审清单技能包

Pure-Python 3.12 stdlib code-review rubric, PR scope/risk evaluator, description auditor, readiness scorer, and review comment template builder.
纯 Python 3.12 标准库实现的代码评审清单与 PR 质量门禁技能包。

- Homepage: <https://superai.fan/plugins/pr-review-checklist>
- License: MIT

## Features / 核心功能

- **Scope Evaluation**: Classifies PR size (`xs`/`s`/`m`/`l`/`xl`), checks directory scatter, and recommends splits for oversized diffs.
  **规模评估**：按改动行数与目录分散度分级并给出拆分建议。
- **PR Body Audit**: Checks summary, motivation, test plan, breaking-change note, rollout/rollback note, and unchecked checklist items.
  **描述审计**：检查摘要、动机、测试计划、破坏性变更与回滚说明。
- **Change Risk Assessment**: Flags sensitive paths (auth, billing, migration, infra, security), computes test-to-source ratio, and suggests reviewer counts.
  **风险评估**：识别敏感目录、评估测试覆盖比例并推荐评审人数。
- **Readiness Scoring**: Scores 0-100 (`A`-`D`) with verdict (`ready_for_review` / `needs_author_prep` / `split_recommended`).
  **就绪度评分**：评估 PR 是否达到可高效评审状态。
- **Review Comment Template**: Generates structured Markdown feedback separating `[blocking]`, `[suggestion]`, and `[nit]` notes.
  **评审评语模板**：生成清晰友好的结构化评审反馈模板。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `evaluate_pr_scope` | Classify PR size, churn, directory scatter, and split advice. |
| `audit_pr_body` | Check PR description completeness and missing checklist sections. |
| `assess_pr_risk` | Score PR risk from sensitive paths, test ratio, and breaking flags. |
| `score_readiness` | Compute reviewer readiness score and actionable author prep steps. |
| `render_review_comment` | Generate a structured Markdown code-review comment template. |

## CLI Usage / 命令行用法

```bash
python -m src.pr_review_checklist --list-tools
python -m src.pr_review_checklist --tool evaluate_pr_scope --args '{"files": ["src/a.py", "tests/test_a.py"], "lines_added": 80, "lines_deleted": 20}'
```

## Python API Example / Python 调用示例

```python
from src.pr_review_checklist import handle_tool

out = handle_tool("assess_pr_risk", {"files": ["migrations/001.sql", "src/auth.py"], "lines_added": 180})
print(out["ok"], out["result"]["risk_level"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
