# git-commit-scope — Monorepo Commit Scope & Module Taxonomy / 单仓提交 Scope 规范与模块归类审计器

Pure Python 3.12 stdlib MCP plugin that validates Conventional Commit scopes against active monorepo packages, detects typos with `difflib` suggestions, flags retired scopes, and measures unscoped churn.

纯 Python 3.12 标准库实现的 MCP 插件，将约定式提交的 Scope 与单仓活跃子包目录对齐校验，提供拼写纠偏建议、废弃 Scope 告警与未标注提交占比分析。

## Tools / 工具列表

| Tool | Description | 说明 |
|---|---|---|
| `validate_commit_scopes` | Validate commit headers against active scopes, global scopes, and retired scopes | 校验提交标题中的 Scope 是否合规并给出纠偏建议 |
| `suggest_scope_from_files` | Infer the canonical monorepo scope(s) from a list of touched file paths | 根据变更文件路径自动推断应使用的规范 Scope |
| `summarize_scope_taxonomy` | Aggregate commit distribution by scope/type and compute unscoped churn % | 按 Scope 与提交类型统计分布并计算未标注占比 |
| `render_scope_audit_report` | Generate a Markdown audit report covering compliance, typos, and module taxonomy | 生成包含合规率、纠偏建议与模块分布的 Markdown 报告 |

## CLI Usage / 命令行用法

```bash
python -m src.git_commit_scope --list-tools
python -m src.git_commit_scope --tool validate_commit_scopes --args '{"commits":["feat(api): add retry"],"active_scopes":["api","web"]}'
```
