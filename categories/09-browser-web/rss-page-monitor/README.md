# RSS Page Monitor / RSS 与网页变更监控

Zero-network pure-Python 3.12 stdlib RSS 2.0 & Atom XML feed parser, entry deduplicator, keyword filter, and content-hash page diff watcher with an optional pluggable fetch callback.

零网络依赖的纯 Python 3.12 标准库 RSS 2.0 / Atom XML 解析器，内置条目去重、关键词过滤及网页内容哈希变更比对功能。

## Features / 核心特性

- **Safe XML Parsing**: Parses RSS 2.0 and Atom 1.0 feeds while rejecting `DOCTYPE`/`ENTITY` declarations.
- **Deduplication & Keyword Filtering**: Deduplicates entries by ID, canonicalized link, or normalized title; supports include/exclude keywords and `seen_ids` state.
- **Page Content-Hash Diff**: Strips HTML noise before hashing with SHA-256 and returns unified diffs, added/removed line counts, and change ratio.
- **Pluggable Fetch Callback**: `PageMonitor(fetcher=...)` accepts any caller-provided callable—zero built-in network imports.

## Tool Specs (MCP / SuperAI)

| Tool Name | Description |
| --- | --- |
| `parse_feed` | Parse RSS 2.0 or Atom XML string into normalized feed metadata and entries. |
| `filter_and_dedup_entries` | Deduplicate feed entries and filter by include/exclude keywords or seen IDs. |
| `diff_page_content` | Compare previous and current HTML/text content with SHA-256 hashes and unified diff. |
| `compute_content_hash` | Compute normalized text extraction and SHA-256 digest for HTML or plain text. |

## CLI Usage / 命令行用法

```bash
python -m src.rss_page_monitor --list-tools
python -m src.rss_page_monitor --tool compute_content_hash --args '{"content":"<p>Hello world</p>","is_html":true}'
```

## Python API Example

```python
from src import handle_tool

res = handle_tool(
    "diff_page_content",
    {"previous": "<p>v1</p>", "current": "<p>v2</p>", "is_html": True},
)
assert res["ok"] is True and res["result"]["changed"] is True
```

## Links & License

- Homepage: https://superai.fan/plugins/rss-page-monitor
- Community: https://github.com/superai-fan
- License: MIT
