# Keep-a-Changelog Format & Link Auditor (`doc-changelog-qa`)

**Keep-a-Changelog 规范与版本日期审计器** — Pure Python 3.12 stdlib auditor verifying `CHANGELOG.md` compliance with Keep-a-Changelog 1.1: allowed category headings, ISO-8601 release dates, descending SemVer ordering, duplicate versions, empty sections, and reference compare links.

## MCP Tools

- `audit_changelog`: runs full structural validation returning pass/fail, compliance score (0–100), and line-referenced issues.
- `check_version_ordering`: inspects SemVer monotonicity and chronological ISO date ordering across all releases.
- `check_compare_links`: verifies every released version heading (and `[Unreleased]`) has a matching bottom reference link definition without orphans.
- `render_changelog_qa_markdown`: emits a Markdown QA audit summary table ready for CI PR comments.

## CLI Usage

```bash
python -m src.doc_changelog_qa --list-tools
python -m src.doc_changelog_qa --tool audit_changelog --args '{"markdown": "# Changelog\n\n## [Unreleased]\n\n## [1.0.0] - 2026-12-01\n### Added\n- Init\n\n[Unreleased]: https://repo.example.com/compare/v1.0.0...HEAD\n[1.0.0]: https://repo.example.com/releases/tag/v1.0.0"}'
```

## 中文说明

纯 Python 标准库 Keep-a-Changelog 规范审计器，检查分类名、日期有效性、版本号降序、重复版本、空章节以及底部对比链接是否一一对应。
