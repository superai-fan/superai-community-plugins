# git-release-note — PR-Metadata to Categorized Release Notes / PR 元数据自动归类与发版说明生成器

Pure Python 3.12 stdlib MCP plugin that groups merged PR metadata by label or Conventional Commit prefix into bilingual categorized release notes with breaking-change callouts, highlight badges, and contributor credits.

纯 Python 3.12 标准库实现的 MCP 插件，按 PR 标签或标题前缀自动归类已合入 PR，生成结构化双语发版说明、破坏性变更提示与贡献者鸣谢清单。

## Tools / 工具列表

| Tool | Description | 说明 |
|---|---|---|
| `categorize_merged_prs` | Classify merged PRs into breaking, feature, bugfix, security, perf, docs, or maintenance buckets | 将已合入 PR 按破坏性变更、新特性、修复、安全、性能、文档等归类 |
| `extract_contributors` | Build deduplicated contributor credits and detect first-time contributors | 去重统计贡献者并识别首次贡献者 |
| `suggest_release_bump` | Recommend major/minor/patch version bump from categorized PR metadata | 根据变更分类自动建议主/次/修订版本号递增 |
| `render_release_notes` | Generate bilingual Markdown release notes with highlights and contributor credits | 生成包含亮点、分类明细与鸣谢的双语 Markdown 发版说明 |

## CLI Usage / 命令行用法

```bash
python -m src.git_release_note --list-tools
python -m src.git_release_note --tool render_release_notes --args '{"version":"v1.4.0","prs":[{"number":42,"title":"feat(api): add batch mode","author":"alice","labels":["feature"]}]}'
```
