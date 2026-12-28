# Podcast Feed Byte-Size & Episode Cap QA (`podcast-rss-size`)

播客 RSS 体积上限与历史剧集裁剪规划器 — 100% pure Python 3.12 stdlib, offline XML analysis with DOCTYPE/ENTITY rejection.

## Features / 功能特性

- **Byte-Budget Audit (`audit_feed_byte_size`)**: Measures exact UTF-8 byte size, gzip-estimated transfer size, channel overhead, average bytes per episode, and checks against directory limits (default 512 KB warning / 1 MB hard limit).
- **Bloated Show-Notes Finder (`find_bloated_episodes`)**: Ranks episodes by byte size, flags heavy HTML markup in `<description>`/`<content:encoded>`, and estimates byte savings from stripping inline HTML.
- **Safe Archive Truncation Plan (`plan_archive_truncation`)**: Recommends how many oldest episodes to archive (while optionally pinning trailers or latest N episodes) to fit cleanly under a target byte cap.
- **Dry-Run Pruned Feed Export (`prune_feed_to_budget`)**: Trims oldest `<item>` nodes offline to produce a valid XML RSS feed under the byte budget.

## MCP Tools / 工具清单

| Tool | Description (EN / ZH) |
| --- | --- |
| `audit_feed_byte_size` | Audit UTF-8 byte size, gzip estimate, and directory limit compliance / 审计 RSS 原始字节、gzip 估算体积与平台上限 |
| `find_bloated_episodes` | Rank largest episodes and flag bloated HTML show notes / 定位体积最大的单集与冗余 HTML 简介 |
| `plan_archive_truncation` | Calculate safe oldest-episode archive plan to meet a byte cap / 规划安全的历史剧集归档裁剪方案 |
| `prune_feed_to_budget` | Emit a pruned RSS XML feed fitting within a byte budget / 裁剪最旧单集并输出达标体积的 RSS XML |

## CLI Usage / 命令行用法

```bash
python -m src.podcast_rss_size --list-tools
python -m src.podcast_rss_size --tool audit_feed_byte_size --args '{"xml_content":""}'
```

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
