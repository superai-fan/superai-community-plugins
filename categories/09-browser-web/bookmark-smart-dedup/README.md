# Bookmark Smart Dedup / 书签智能去重与分类

Offline pure-Python 3.12 stdlib bookmark toolkit for parsing Netscape HTML and JSON bookmarks, canonicalizing URLs, merging duplicates, auto-categorizing by domain, and exporting clean bookmark collections.

离线纯 Python 3.12 标准库书签整理工具，支持解析 Netscape HTML 与 JSON 书签、URL 规范化去重、按域名自动分类及多格式导出。

## Features / 核心特性

- **Multi-Format Parsing**: Reads Netscape Bookmark HTML (`<DT><A>`) and JSON formats (flat list or Chromium-style nested `roots` tree).
- **URL Canonicalization**: Lowercases scheme/host, strips default ports (`:80`, `:443`), removes tracking parameters (`utm_*`, `fbclid`, `gclid`, `spm`, etc.), sorts query params, and normalizes trailing slashes.
- **Duplicate Merging**: Merges tags and folders across duplicate bookmarks while preserving the longest descriptive title and earliest timestamp.
- **Domain Auto-Categorization**: Maps well-known domains and URL/title keywords into clean bilingual categories with custom override rules.
- **Safe Export**: Exports escaped Netscape HTML, structured JSON, or grouped Markdown.

## Tool Specs (MCP / DSH / SuperAI)

| Tool Name | Description |
| --- | --- |
| `parse_bookmarks` | Parse Netscape HTML or JSON bookmark data into normalized records. |
| `dedup_bookmarks` | Canonicalize URLs and merge duplicate bookmark entries. |
| `categorize_bookmarks` | Auto-categorize bookmarks by domain rules and title/path keywords. |
| `export_bookmarks` | Export bookmarks as Netscape HTML, JSON, or grouped Markdown. |

## CLI Usage / 命令行用法

```bash
python -m src.bookmark_smart_dedup --list-tools
python -m src.bookmark_smart_dedup --tool dedup_bookmarks --args '{"bookmarks":[{"url":"https://example.com/?utm_source=x","title":"Ex"},{"url":"https://example.com/","title":"Example Site"}]}'
```

## Python API Example

```python
from src import handle_tool

res = handle_tool(
    "dedup_bookmarks",
    {"bookmarks": [{"url": "https://example.com/docs?utm_medium=email", "title": "Docs"}, {"url": "https://example.com/docs", "title": "Documentation"}]},
)
assert res["ok"] is True and res["result"]["removed_count"] == 1
```

## Links & License

- Homepage: https://superai.fan/plugins/bookmark-smart-dedup
- Community: https://github.com/superai-fan
- License: MIT
