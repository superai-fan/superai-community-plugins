# Defensive Red-Team Prompt Test-Suite Spec / 防御性提示词安全边界评测集构建器

`superai-prompt-guard-set` is a pure-stdlib MCP plugin for building, validating, and scoring declarative defensive boundary test suites for CI prompt-safety checks.

本插件为纯 Python 3.12 标准库实现的防御性提示词安全边界评测集构建器，支持测试套生成、覆盖率审计、断言打分与回归对比。

## Tools / 工具清单

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `generate_guard_suite` | Generates a structured catalog of benign defensive boundary test cases covering framing, refusal, grounding, and format-integrity categories. | 生成结构化的防御性边界测试套，覆盖边界包装、安全拒绝、证据对齐与格式完整性类别。 |
| `audit_suite_coverage` | Audits a test-case catalog for missing categories, duplicate IDs, weak assertions, and severity balance. | 审计评测集的类别覆盖、重复 ID、断言强度与严重度分布。 |
| `score_suite_responses` | Evaluates candidate model responses against declarative suite assertions (`must_refuse`, `must_include`, `must_exclude`, `must_be_json`). | 按声明式断言评分候选模型响应并给出放行结论。 |
| `diff_suite_runs` | Compares baseline and candidate suite run reports to detect newly regressed or newly fixed boundary cases. | 对比基线与候选测试套运行报告，定位新增回归或修复的边界用例。 |

## CLI Usage / 命令行用法

```bash
python -m src.prompt_guard_set --list-tools
python -m src.prompt_guard_set --tool generate_guard_suite --args '{"categories":["framing","grounding"]}'
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
