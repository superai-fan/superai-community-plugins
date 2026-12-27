# Feed & Atom Studio / RSS/Atom 订阅源工作室

Pure-Python 3.12 stdlib RSS 2.0, Atom 1.0, and JSON Feed 1.1 parser, validator, converter, and merger.
纯 Python 3.12 标准库 RSS 2.0、Atom 1.0 与 JSON Feed 1.1 解析、校验、转换与合并插件。

- Homepage: <https://superai.fan>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Unified Parsing**: Auto-detects and normalizes RSS 2.0, Atom 1.0, and JSON Feed 1.1 into a common schema while blocking DTD/ENTITY XML declarations.
  **统一解析**：自动识别并归一化 RSS 2.0、Atom 1.0 与 JSON Feed 1.1，并阻断 DTD/ENTITY 声明以防 XML 实体攻击。
- **Quality & Safety Validation**: Flags missing/duplicate IDs, malformed dates, relative or non-HTTP links, and risky embedded HTML tags or event handlers.
  **质量与安全校验**：检测缺失/重复 ID、非法日期、非 HTTP 链接及内嵌危险 HTML 标签与事件属性。
- **Lossless Format Conversion**: Converts seamlessly among `rss2`, `atom1`, and `jsonfeed1.1`.
  **格式互转**：支持在 `rss2`、`atom1` 与 `jsonfeed1.1` 之间相互转换。
- **Filter & Deduplicating Merge**: Filters entries by keyword, tag, author, or date window and merges mixed-format feeds without duplicates.
  **筛选与去重合并**：按关键词、标签、作者与时间范围过滤，并跨格式合并去重排序。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `parse_feed` | Auto-detect and normalize an RSS 2.0, Atom 1.0, or JSON Feed 1.1 document. |
| `validate_feed` | Validate feed metadata, dates, IDs, links, and embedded HTML safety. |
| `convert_feed` | Convert a feed document to `rss2`, `atom1`, or `jsonfeed1.1`. |
| `filter_feed` | Filter entries by query, tag, author, date range, and limit. |
| `merge_and_dedupe_feeds` | Merge multiple feeds, deduplicate entries, and sort newest-first. |

## CLI Usage / 命令行用法

```bash
python -m src.feed_atom_studio --list-tools
python -m src.feed_atom_studio --tool parse_feed --args '{"content": "{\"version\": \"https://jsonfeed.org/version/1.1\", \"title\": \"Demo\", \"items\": []}"}'
```

## Python API Example / Python 调用示例

```python
from src.feed_atom_studio import handle_tool

feed_json = '{"title": "Demo", "items": [{"id": "1", "title": "Hello", "url": "https://example.com/1"}]}'
out = handle_tool("validate_feed", {"content": feed_json})
print(out["ok"], out["result"]["verdict"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
