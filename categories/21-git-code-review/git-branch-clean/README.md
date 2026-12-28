# git-branch-clean — Stale, Merged & Orphan Branch Cleanup QA / 陈旧与已合入分支清理策略审计器

Pure Python 3.12 stdlib MCP plugin for analyzing Git branch metadata JSON (age, merge state, open PRs, ahead/behind counts, and protected patterns) to generate safe phased pruning plans.

纯 Python 3.12 标准库实现的 MCP 插件，用于分析分支元数据（年龄、合入状态、关联 PR、领先/落后提交数与保护模式），输出安全分阶段的分支清理方案与 Markdown 审计报告。

## Tools / 工具列表

| Tool | Description | 说明 |
|---|---|---|
| `classify_branches` | Classify branches into `protected`, `keep_active`, `delete_merged`, `archive_stale`, `review_orphan`, or `hold_open_pr` | 按保护规则、活跃度、合入与 PR 状态对分支分类 |
| `build_pruning_plan` | Group deletable and stale branches into phased cleanup batches with safety checks | 将待清理分支编排为分阶段安全删除/归档批次 |
| `summarize_branch_owners` | Aggregate stale/merged branch debt by author or team prefix | 按作者统计积压的陈旧与已合入分支数量 |
| `render_cleanup_report` | Generate a Markdown cleanup report with advisory commands (read-only text) | 生成包含分阶段清单与建议命令的 Markdown 清理报告 |

## CLI Usage / 命令行用法

```bash
python -m src.git_branch_clean --list-tools
python -m src.git_branch_clean --tool classify_branches --args '{"branches":[{"name":"feat/old","merged":true,"days_since_commit":45}]}'
```
