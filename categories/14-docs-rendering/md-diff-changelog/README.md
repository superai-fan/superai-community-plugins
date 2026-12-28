# Two-Version Docs Diff & Migration Notes (`md-diff-changelog`)

**双版本技术文档结构差异与迁移说明器** — Pure Python 3.12 stdlib section-aware Markdown differ comparing two documentation versions across headings, API tables, and fenced code blocks to produce crisp migration guides.

## MCP Tools

- `diff_doc_sections`: identifies added, removed, and modified sections with line-level change ratios.
- `diff_code_blocks`: compares fenced code snippets across v1 and v2 docs (added, removed, language/content changes).
- `diff_markdown_tables`: detects added/removed table headers and rows between two document revisions.
- `generate_migration_notes`: synthesizes a structured Markdown migration guide highlighting breaking removals, changed APIs, and updated snippets.

## CLI Usage

```bash
python -m src.md_diff_changelog --list-tools
python -m src.md_diff_changelog --tool generate_migration_notes --args '{"old_md": "# API\n## Old\nGone", "new_md": "# API\n## New\nAdded"}'
```

## 中文说明

基于纯 Python 标准库的章节级 Markdown 对比器，识别增删改标题、表格行变化与代码块变更，自动生成升级迁移指南。
