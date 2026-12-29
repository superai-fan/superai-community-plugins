# Pull Request Description & Evidence Linter (`pr-template-lint`)

PR 描述规范与验证证据审计器 — Pure Python stdlib MCP plugin auditing pull request templates and bodies for required sections, concrete verification evidence, linked issues, checklist completion, risk/rollback plans, and breaking-change callouts.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `audit_pr_body` | Audit a PR body for required sections, test evidence, checklist items, and score (0–100). | 审计 PR 正文必填章节、测试证据、清单勾选率并给出 0–100 评分。 |
| `parse_pr_checklist` | Extract Markdown checkbox tasks and report checked/unchecked counts and completion %. | 解析 Markdown 复选框任务列表，统计已完成/未完成数量与完成率。 |
| `detect_missing_evidence` | Flag vague verification claims lacking command outputs, test counts, or metrics. | 识别缺少具体命令、测试结果或指标的空洞验证描述。 |
| `generate_pr_template` | Generate a structured bilingual PR template tailored to feature, fix, or refactor changes. | 按功能/修复/重构类型生成结构化双语 PR 描述模板。 |

## CLI Usage / 命令行用法

```bash
python -m src.pr_template_lint --list-tools
python -m src.pr_template_lint --tool generate_pr_template --args '{"kind":"feat","include_zh":true}'
```

## Testing / 运行测试

```bash
python -m pytest -q
```

## Zero-Trust Notes / 零信任说明

- Pure Python 3.12 standard library only (`argparse`, `json`, `re`, `typing`).
- Pure Markdown text analysis; zero network or subprocess access.
