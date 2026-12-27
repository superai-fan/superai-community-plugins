# Custom Commit Message Policy & Autofixer (`commit-lint-rules`)

提交信息规范检查与自动修复器 — Pure Python stdlib MCP plugin for checking commit messages against configurable team policies and generating deterministic autofixes (type lowercasing, trailing-period removal, imperative mood normalization, body wrapping, and ticket-reference checking).

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `lint_commit_message` | Validate a single commit message against policy rules with line-level diagnostics and score. | 按策略规则校验单条提交信息，输出规则违例明细与规范评分。 |
| `autofix_commit_message` | Apply safe deterministic rewrites (case, punctuation, imperative verb, wrap) and return diff summary. | 对提交信息执行确定性安全修复（大小写、句点、祈使动词、正文折行）。 |
| `batch_lint_commits` | Lint a list of commit messages and aggregate pass rate plus most common rule violations. | 批量校验提交历史列表，统计通过率与高频违例规则排行榜。 |
| `explain_policy_rules` | Return the effective policy rule definitions merged with any custom overrides. | 返回合并自定义覆盖后的生效提交规范规则说明。 |

## CLI Usage / 命令行用法

```bash
python -m src.commit_lint_rules --list-tools
python -m src.commit_lint_rules --tool autofix_commit_message --args '{"message":"Feat(api): Added retry logic."}'
```

## Testing / 运行测试

```bash
python -m pytest -q
```

## Zero-Trust Notes / 零信任说明

- Pure Python 3.12 standard library only (`argparse`, `json`, `re`, `textwrap`, `typing`).
- Pure string analysis; zero git subprocess, filesystem, or network access.
