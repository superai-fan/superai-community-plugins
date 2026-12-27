# Monorepo Changelog Aggregator & Linter / 多仓变更日志汇总与格式化器

**Plugin ID:** `superai-changelog-md-merge`  
**Category:** 文档与渲染  
**Execution Mode:** `cloud_mcp`  
**License:** MIT

## Overview / 简介

Pure Python 3.12 standard-library toolkit for Keep-a-Changelog management across monorepo sub-packages: parses release sections, lints SemVer validity, ISO dates, duplicate versions, and descending order; merges multi-package changelog fragments with deduplication and package scope tags; and renders a zero-CDN self-contained HTML release notes portal.

纯 Python 3.12 标准库实现的 Monorepo 变更日志管理工具，支持解析 Keep-a-Changelog 结构、校验 SemVer 规范与日期倒序、检测重复版本、汇总去重多个子包的变更片段并自动添加包名标签，以及渲染零外链 HTML 发布门户页面。

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `parse_changelog` | Parse Keep-a-Changelog Markdown into structured releases and categories. | 将 Keep-a-Changelog Markdown 解析为结构化版本与分类列表。 |
| `lint_changelog` | Validate SemVer tags, ISO dates, order, duplicates, and category names. | 校验版本号、ISO 日期、倒序排列、重复版本与规范分类名称。 |
| `merge_package_changelogs` | Merge and deduplicate changelog fragments across sub-packages. | 汇总并去重多子包变更日志，生成统一 Markdown。 |
| `render_release_portal_html` | Render a zero-CDN self-contained HTML release portal with version sidebar. | 渲染含版本侧边导航与分类徽章的零外链 HTML 发布说明门户。 |

## CLI Usage / 命令行用法

```bash
python -m src.changelog_md_merge --list-tools

python -m src.changelog_md_merge --tool lint_changelog --args '{"markdown":"# Changelog\n## [1.0.0] - 2026-12-26\n### Added\n- Initial release."}'
```

## Testing / 测试

```bash
python -m pytest -q
```
