# Unreleased Changelog vs Merged PR Drift QA (`changelog-unrel-qa`)

未发布变更日志与合入提交对齐质检器 — Pure Python stdlib MCP plugin reconciling Keep-a-Changelog `[Unreleased]` sections against merged PR/commit records to catch missing user-facing release notes, stray/orphan entries, and generate categorized draft additions.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `parse_unreleased_section` | Parse Keep-a-Changelog `[Unreleased]` subsections (`Added`, `Changed`, `Fixed`, etc.) and referenced IDs. | 解析 `[Unreleased]` 各分类子章节、条目与关联 PR/单号。 |
| `audit_changelog_drift` | Compare merged PRs/commits against Unreleased entries flagging missing notes and stray items. | 对比已合入 PR 与 Unreleased 条目，检出漏写与孤立条目。 |
| `draft_missing_entries` | Build ready-to-paste Keep-a-Changelog bullets grouped by subsection for undocumented PRs. | 为未记录的用户可见 PR 生成分类 Keep-a-Changelog 草稿条目。 |
| `render_drift_report` | Output a Markdown QA reconciliation report with sync status and drafted patch. | 输出含同步状态与建议补充草稿的 Markdown 质检报告。 |

## CLI Usage / 命令行用法

```bash
python -m src.changelog_unrel_qa --list-tools
python -m src.changelog_unrel_qa --tool parse_unreleased_section --args '{"changelog":"## [Unreleased]\n### Added\n- Caching (#10)\n"}'
```

## Testing / 运行测试

```bash
python -m pytest -q
```

## Zero-Trust Notes / 零信任说明

- Pure Python 3.12 standard library only (`argparse`, `json`, `re`, `typing`).
- Pure text reconciliation; zero git subprocess, filesystem, or network access.
