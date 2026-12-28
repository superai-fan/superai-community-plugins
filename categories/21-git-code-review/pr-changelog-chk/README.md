# pr-changelog-chk — PR Conventional Title vs Changelog Gate / PR 规范标题与变更日志条目对齐门禁

Pure Python 3.12 stdlib MCP plugin that validates PR Conventional Commit titles against PR labels and verifies that user-facing `feat`/`fix`/`perf`/breaking changes include a matching `CHANGELOG.md` entry.

纯 Python 3.12 标准库实现的 MCP 插件，校验 PR 约定式标题与标签的语义一致性，并检查面向用户的 `feat`/`fix`/`perf`/破坏性变更是否附带对应的 `CHANGELOG.md` 条目。

## Tools / 工具列表

| Tool | Description | 说明 |
|---|---|---|
| `check_pr_changelog` | Validate PR title type, labels, breaking flag, and CHANGELOG entry presence | 校验 PR 标题类型、标签一致性及 CHANGELOG 条目是否齐全 |
| `audit_pr_batch` | Audit a batch of PRs and compute changelog alignment compliance % | 批量审计多个 PR 并统计对齐合规率 |
| `suggest_changelog_entry` | Generate a Keep-a-Changelog bullet line from a PR title and number | 根据 PR 标题与编号自动生成规范变更日志条目 |
| `render_changelog_gate_md` | Render a Markdown PR changelog alignment gate report | 生成包含门禁结果与建议条目的 Markdown 报告 |

## CLI Usage / 命令行用法

```bash
python -m src.pr_changelog_chk --list-tools
python -m src.pr_changelog_chk --tool check_pr_changelog --args '{"title":"feat(cli): add export","number":18,"changed_files":["src/cli.py"],"labels":["feature"]}'
```
