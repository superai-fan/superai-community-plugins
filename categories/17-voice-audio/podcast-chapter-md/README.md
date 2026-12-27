# Podcast Chapters to YouTube/JSON/VTT (`podcast-chapter-md`)

播客章节多平台时间轴格式一键互转器 — 100% pure Python 3.12 stdlib.

## Features / 功能特性

- **Multi-Format Chapter Converter (`convert_chapters`)**: Converts chapters seamlessly between `markdown`, `youtube` (video-description lines), `podcast20_json` (Podcasting 2.0 `version: "1.2.0"` schema), and `webvtt` chapter tracks.
- **Flexible Parser (`parse_chapter_text`)**: Auto-detects or explicitly parses Markdown bulleted timestamps, plain description lines, Podcasting 2.0 JSON, or `WEBVTT` cue blocks.
- **Platform Rules Audit (`validate_chapters_spec`)**: Checks video-platform requirements (starts at `00:00`, >= 3 chapters, >= 10s minimum chapter length, strictly ascending start times, non-empty titles).
- **One-Shot Export Bundle (`export_all_chapter_formats`)**: Produces Markdown, video-description text, Podcasting 2.0 JSON, and WebVTT simultaneously from a single source.

## MCP Tools / 工具清单

| Tool | Description (EN / ZH) |
| --- | --- |
| `convert_chapters` | Convert chapters between Markdown, video-description, Podcasting 2.0 JSON, and WebVTT / 在多种播客章节格式间一键互转 |
| `parse_chapter_text` | Parse chapter text or JSON into normalized timestamp objects / 将任意章节文本或 JSON 解析为标准结构 |
| `validate_chapters_spec` | Validate start-at-zero, count, spacing, and ordering rules / 校验平台章节规范（00:00 起点、最短时长、单调递增） |
| `export_all_chapter_formats` | Export all 4 target chapter formats in one call / 一键同时导出全部 4 种目标章节格式 |

## CLI Usage / 命令行用法

```bash
python -m src.podcast_chapter_md --list-tools
python -m src.podcast_chapter_md --tool convert_chapters --args '{"content":"00:00 Intro\n01:30 Topic","target_format":"podcast20_json"}'
```

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
