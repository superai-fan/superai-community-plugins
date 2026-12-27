# Multi-Show Podcast Feed Aggregator & QA (`podcast-rss-merge`)

多档播客订阅源聚合与去重质检器 — 100% pure Python 3.12 stdlib, offline XML processing with zero network calls.

## Features / 功能特性

- **Chronological Feed Merge (`merge_podcast_feeds`)**: Combines multiple podcast RSS 2.0 XML documents into one chronological (newest-first) master RSS feed with optional `[Show Name]` title prefixing, XML escaping, and GUID/enclosure deduplication.
- **Episode Deduplication (`dedupe_feed_episodes`)**: Detects duplicate episodes across feeds by GUID (case-insensitive trimmed) or normalized enclosure URL, reporting kept items and duplicate conflict details.
- **Multi-Feed Statistics (`summarize_multi_feed_stats`)**: Computes per-show episode counts, total duration (HH:MM:SS and seconds), publication date span, and duplicate counts.
- **Enclosure QA (`audit_enclosure_links`)**: Validates enclosure `url`, `type`, and `length` attributes across all feeds (HTTPS enforcement, audio MIME check, positive byte length, optional allowed-host / RFC 2606 domain check).
- **XML Safety**: Rejects `<!DOCTYPE` and `<!ENTITY` declarations prior to parsing.

## MCP Tools / 工具清单

| Tool | Description (EN / ZH) |
| --- | --- |
| `merge_podcast_feeds` | Merge multiple podcast RSS XML feeds into a unified chronological RSS 2.0 feed / 合并多档播客 RSS 源为按时间倒序的统一订阅源 |
| `dedupe_feed_episodes` | Identify and remove duplicate episodes by GUID or enclosure URL / 基于 GUID 或音频地址识别并去除重复单集 |
| `summarize_multi_feed_stats` | Compute per-show episode, duration, duplicate, and date-range stats / 统计各档播客的单集数、总时长、重复数与日期跨度 |
| `audit_enclosure_links` | Audit enclosure HTTPS URLs, MIME types, and byte lengths / 质检单集 enclosure 的 HTTPS、MIME 类型与字节长度 |

## CLI Usage / 命令行用法

```bash
python -m src.podcast_rss_merge --list-tools
python -m src.podcast_rss_merge --tool summarize_multi_feed_stats --args '{"feeds": []}'
```

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
