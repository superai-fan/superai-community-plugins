# Podcast RSS Feed Auditor / 播客 RSS 订阅源审计器

Pure-Python 3.12 stdlib podcast RSS/iTunes XML feed parser, validator, and directory-readiness auditor.
纯 Python 3.12 标准库播客 RSS/iTunes XML 订阅源解析、校验与目录上线就绪度审计插件。

- Homepage: <https://superai.fan>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Entity-Safe Parsing**: Safely parses podcast RSS 2.0 XML with iTunes namespace tags while rejecting `DOCTYPE`/`ENTITY` declarations.
  **实体安全解析**：基于标准库 `ElementTree` 解析含 `itunes:` 命名空间的播客 XML 并阻断 DTD/ENTITY 声明。
- **Directory Readiness Audit**: Validates required show metadata (`title`, `description`, `language`, `itunes:image`, `itunes:category`, `itunes:explicit`, `itunes:author`).
  **播客目录合规检查**：校验频道标题、简介、语言、封面、分类、分级标记与作者信息。
- **Episode & Enclosure Validation**: Checks `enclosure` `url`/`length`/`type`, `itunes:duration` syntax, duplicate/missing GUIDs, and RFC 2822 publish dates.
  **单集与音频校验**：检测 `enclosure` 完整性、时长格式、GUID 唯一性及发布日期有效性。
- **Duration & Catalog Analytics**: Computes total/average/min/max episode duration, audio bytes, and generates episode CSV/JSON summaries.
  **时长与容量统计**：统计节目总时长、均值、音频总字节并生成简洁单集清单。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `parse_podcast_feed` | Parse podcast RSS/iTunes XML into normalized show and episode records. |
| `audit_podcast_feed` | Audit show and episode compliance for podcast directory submission. |
| `validate_episode_enclosures` | Validate `enclosure` URL, MIME type, and byte length across episodes. |
| `summarize_podcast_stats` | Compute total runtime, average duration, and total audio bytes. |
| `parse_duration_seconds` | Parse `HH:MM:SS`, `MM:SS`, or integer seconds `itunes:duration` strings. |

## CLI Usage / 命令行用法

```bash
python -m src.rss_podcast_audit --list-tools
python -m src.rss_podcast_audit --tool parse_duration_seconds --args '{"value": "01:12:30"}'
```

## Python API Example / Python 调用示例

```python
from src.rss_podcast_audit import handle_tool

out = handle_tool("parse_duration_seconds", {"value": "45:10"})
print(out["ok"], out["result"]["seconds"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
