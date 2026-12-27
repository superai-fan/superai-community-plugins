# Keep-a-Changelog to Atom/JSON Feed Engine / 变更日志转 Atom 与 JSON Feed 编译器

**Plugin ID:** `superai-changelog-rss-gen`  
**Category:** 文档与渲染  
**Execution Mode:** `cloud_mcp`  
**License:** MIT

## Overview / 简介

Pure Python 3.12 standard-library feed generator converting Keep-a-Changelog Markdown into standards-compliant Atom 1.0 XML and JSON Feed 1.1 artifacts: extracts version headings, dates, and categorized entries; generates stable entry IDs and RFC 3339 timestamps; defaults to safe RFC 2606 URLs (`https://releases.example.com`); and summarizes release counts by category.

纯 Python 3.12 标准库实现的变更日志订阅源编译器，将 Keep-a-Changelog Markdown 转换为符合规范的 Atom 1.0 XML 与 JSON Feed 1.1 文件，生成稳定条目 ID 与 RFC 3339 时间戳，默认采用安全域名 `https://releases.example.com`，并输出分类条目统计。

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `parse_changelog_releases` | Parse Keep-a-Changelog Markdown into structured releases and categories. | 解析 Keep-a-Changelog 文档为结构化版本与分类条目。 |
| `render_atom_feed` | Render parsed releases as valid Atom 1.0 XML (`application/atom+xml`). | 将版本记录编译为合法的 Atom 1.0 XML 订阅源。 |
| `render_json_feed` | Render parsed releases as JSON Feed 1.1 (`application/feed+json`). | 将版本记录编译为标准 JSON Feed 1.1 对象与文本。 |
| `summarize_changelog_stats` | Compute per-release and global counts across changelog categories. | 统计各版本及全局的变更分类条目数量。 |

## CLI Usage / 命令行用法

```bash
python -m src.changelog_rss_gen --list-tools

python -m src.changelog_rss_gen --tool render_json_feed --args '{"markdown":"## [1.0.0] - 2026-12-26\n### Added\n- Initial release."}'
```

## Testing / 测试

```bash
python -m pytest -q
```
