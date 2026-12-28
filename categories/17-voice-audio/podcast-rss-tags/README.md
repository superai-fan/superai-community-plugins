# Apple/Spotify Podcast Namespace Tag QA (`podcast-rss-tags`)

播客标准命名空间与节目分类标签审计器 — 100% pure Python 3.12 stdlib, offline XML validation with DOCTYPE/ENTITY rejection.

## Features / 功能特性

- **Namespace & Tag QA (`audit_podcast_rss_tags`)**: Audits channel-level and item-level `itunes:` and `podcast:` XML tags (explicit flag, category allowlist, episodeType, season/episode numbers, transcript URLs, chapters, `podcast:locked`, and `podcast:guid`).
- **Category Validator (`validate_itunes_categories`)**: Checks `<itunes:category text="...">` values and subcategories against Apple Podcasts' standard top-level taxonomy.
- **Podcasting 2.0 Coverage (`score_podcast20_adoption`)**: Scores adoption of modern Podcasting 2.0 tags (`locked`, `guid`, `transcript`, `chapters`, `funding`, `person`, `soundbite`) with actionable suggestions.
- **Metadata Extraction (`extract_namespace_summary`)**: Returns structured JSON summary of channel and episode namespace fields.

## MCP Tools / 工具清单

| Tool | Description (EN / ZH) |
| --- | --- |
| `audit_podcast_rss_tags` | Validate iTunes and Podcasting 2.0 RSS tags with error/warning report / 全面校验播客 RSS 的 iTunes 与 Podcasting 2.0 标签 |
| `validate_itunes_categories` | Check declared `<itunes:category>` values against standard Apple taxonomy / 校验播客分类标签是否符合 Apple 标准目录 |
| `score_podcast20_adoption` | Score Podcasting 2.0 tag adoption across feed and episodes / 评估订阅源对 Podcasting 2.0 新标签的覆盖度 |
| `extract_namespace_summary` | Extract normalized channel/episode namespace metadata as JSON / 提取结构化的频道与单集命名空间元数据 |

## CLI Usage / 命令行用法

```bash
python -m src.podcast_rss_tags --list-tools
python -m src.podcast_rss_tags --tool validate_itunes_categories --args '{"xml_content":""}'
```

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
