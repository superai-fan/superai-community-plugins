# SemVer Unreleased-to-Release Promoter (`changelog-semver`)

**变更日志未发布段转正式发版晋升器** — Pure Python 3.12 stdlib helper for Keep-a-Changelog documents: validates `[Unreleased]` content, recommends next SemVer bump (`major`/`minor`/`patch`), promotes unreleased items to a dated release section, and generates safe compare links (default `https://repo.example.com`).

## MCP Tools

- `validate_unreleased`: checks `[Unreleased]` presence, allowed section headers (`Added`, `Changed`, `Deprecated`, `Removed`, `Fixed`, `Security`), and non-empty bullet entries.
- `recommend_next_version`: inspects `[Unreleased]` sections (and breaking markers) to propose the next SemVer version.
- `promote_unreleased`: promotes `[Unreleased]` entries into `## [X.Y.Z] - YYYY-MM-DD`, resets an empty `[Unreleased]` block, and updates bottom compare links.
- `list_release_history`: lists all released versions, dates, and entry counts in chronological document order.

## CLI Usage

```bash
python -m src.changelog_semver --list-tools
python -m src.changelog_semver --tool recommend_next_version --args '{"markdown": "# Changelog\n## [Unreleased]\n### Added\n- Fast mode\n## [1.0.0] - 2026-12-01\n### Added\n- Init"}'
```

## 中文说明

纯 Python 标准库 Keep-a-Changelog 发版晋升器，校验 `[Unreleased]` 段落规范、智能推荐主/次/修订号递增、自动生成正式发版标题并维护底部版本对比链接。
