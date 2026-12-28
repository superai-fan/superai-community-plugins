# pr-bot-summary — Diff-to-Reviewer File-Tour & Risk Guide / PR 变更文件导览与重点评审路径生成器

Pure Python 3.12 stdlib MCP plugin that turns unified diffs or changed-file lists into a structured reviewer reading tour (`schema` -> `core` -> `adapters` -> `config` -> `tests` -> `docs`) with per-file risk tags and estimated review time.

纯 Python 3.12 标准库实现的 MCP 插件，将 Unified Diff 或变更文件列表编排为最优评审阅读顺序（`schema` -> `core` -> `adapters` -> `config` -> `tests` -> `docs`），标注文件级风险标签并估算评审耗时。

## Tools / 工具列表

| Tool | Description | 说明 |
|---|---|---|
| `parse_unified_diff` | Parse unified diff text into per-file additions, deletions, hunks, and status | 解析 Unified Diff 提取每文件的增删行数、代码块与状态 |
| `build_review_tour` | Order changed files into logical architectural layers with per-file risk tags | 按架构层级编排评审阅读顺序并标注风险等级与焦点 |
| `estimate_review_effort` | Estimate review duration and flag missing test coverage relative to source changes | 估算评审耗时并识别源代码变更缺少配套测试的情况 |
| `render_pr_tour_comment` | Generate a ready-to-post Markdown PR reviewer guide comment | 生成可直接用于评审协作的 Markdown 文件导览评论 |

## CLI Usage / 命令行用法

```bash
python -m src.pr_bot_summary --list-tools
python -m src.pr_bot_summary --tool build_review_tour --args '{"files":[{"path":"migrations/001.sql","additions":20,"deletions":2},{"path":"tests/test_app.py","additions":40,"deletions":0}]}'
```
