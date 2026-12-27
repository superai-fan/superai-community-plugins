# Structured PR Review Rubric & Score Builder (`code-review-rubric`)

结构化代码评审量表与反馈生成器 — Pure Python stdlib MCP plugin for weighted multi-dimension PR scoring (correctness, tests, readability, security, performance, docs), severity-tagged review comment formatting (Conventional Comments style), and Markdown scorecard generation.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `score_pr_rubric` | Score a PR across weighted dimensions (0–5 scale) and compute decision verdict. | 按 0–5 分制与加权维度计算 PR 综合评分与审查结论。 |
| `format_review_comments` | Tag review comments with Conventional Comments labels (`blocker`, `issue`, `suggestion`, `nit`, `praise`). | 将评审意见格式化为分级标签化建设性反馈。 |
| `compare_rubric_presets` | Return weights and criteria definitions for `default`, `security`, and `frontend` presets. | 对比 `default`、`security` 与 `frontend` 量表预设权重与标准。 |
| `render_rubric_summary` | Produce a complete Markdown review summary combining rubric scores and tagged comments. | 综合量表得分与分级反馈生成完整的 Markdown 评审总结。 |

## CLI Usage / 命令行用法

```bash
python -m src.code_review_rubric --list-tools
python -m src.code_review_rubric --tool score_pr_rubric --args '{"scores":{"correctness":5,"tests":4,"readability":4,"security":5,"performance":4,"docs":3}}'
```

## Testing / 运行测试

```bash
python -m pytest -q
```

## Zero-Trust Notes / 零信任说明

- Pure Python 3.12 standard library only (`argparse`, `json`, `typing`).
- Pure scoring and Markdown formatting; zero network or subprocess access.
