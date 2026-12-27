# Podcast Feed Snapshot Diff & Regression (`podcast-rss-diff`)

播客 RSS 订阅源版本差异与回归检测器 — 100% pure Python 3.12 stdlib, offline XML diffing with DOCTYPE/ENTITY rejection.

## Features / 功能特性

- **Snapshot Diff (`diff_podcast_feeds`)**: Compares a baseline RSS XML snapshot against a candidate snapshot, reporting channel metadata changes, added episodes, removed episodes, and modified episodes (title, pubDate, duration, enclosure URL/length/type).
- **GUID Mutation Detector (`detect_guid_mutations`)**: Flags episodes whose enclosure URL or title remained stable while their GUID changed (which causes duplicate downloads in podcast apps).
- **Regression Gate (`check_feed_regressions`)**: Returns a strict pass/fail gate flagging removed episodes, GUID mutations, dropped enclosures, HTTP downgrades, or zeroed durations.
- **Markdown Changelog (`render_feed_diff_markdown`)**: Renders a concise bilingual-friendly summary report for release reviews.

## MCP Tools / 工具清单

| Tool | Description (EN / ZH) |
| --- | --- |
| `diff_podcast_feeds` | Diff two podcast RSS XML snapshots across channel and episode fields / 对比两版播客 RSS 快照的频道与单集差异 |
| `detect_guid_mutations` | Detect episodes with unchanged title/URL but mutated GUIDs / 检测标题或音频地址未变但 GUID 发生变更的隐患 |
| `check_feed_regressions` | Run a pass/fail regression gate across two feed snapshots / 执行播客订阅源发版回归门禁校验 |
| `render_feed_diff_markdown` | Render feed diff and regression alerts as Markdown / 输出 Markdown 格式的订阅源差异与告警报告 |

## CLI Usage / 命令行用法

```bash
python -m src.podcast_rss_diff --list-tools
python -m src.podcast_rss_diff --tool check_feed_regressions --args '{"old_xml":"","new_xml":""}'
```

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
