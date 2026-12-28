# PR Review Gate & Policy Checklist Engine (`pr-checklist-gate`)

PR 合入检查清单与门禁引擎 — Pure Python stdlib MCP plugin that evaluates pull request metadata against configurable merge policies (`default`, `strict`, `hotfix`), produces auditable pass/warn/block receipts, and renders Markdown PR review checklists.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `evaluate_pr_gate` | Evaluate PR metadata against policy rules (approvals, CI, size, tests, labels, issues, draft/conflicts). | 根据策略规则评估 PR 元数据，输出通过/警告/阻塞门禁回执。 |
| `build_review_checklist` | Generate a structured Markdown review checklist tailored to changed areas and gate findings. | 结合变更领域与门禁结果生成结构化 Markdown 评审清单。 |
| `compare_policy_profiles` | Compare how a PR scores across `default`, `strict`, and `hotfix` merge policy profiles. | 对比同一 PR 在 `default`、`strict` 与 `hotfix` 策略下的门禁结果。 |
| `lint_pr_description` | Audit PR title/body for Conventional title, linked issue references, summary sections, and test plan. | 检查 PR 标题规范、关联单号、摘要章节与测试计划完整性。 |

## CLI Usage / 命令行用法

```bash
python -m src.pr_checklist_gate --list-tools
python -m src.pr_checklist_gate --tool evaluate_pr_gate --args '{"pr":{"title":"feat: add cache","body":"Summary\nCloses #12\n\n## Test Plan\npytest","lines_changed":80,"test_lines":30,"approvals":2,"ci_passed":true}}'
```

## Testing / 运行测试

```bash
python -m pytest -q
```

## Zero-Trust Notes / 零信任说明

- Pure Python 3.12 standard library only (`argparse`, `json`, `re`, `typing`).
- Pure policy evaluation over JSON input; zero network or subprocess access.
