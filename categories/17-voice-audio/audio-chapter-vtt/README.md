# WebVTT Chapter Track & Cue-Overlap Linter (`audio-chapter-vtt`)

WebVTT 章节轨生成与时间轴重叠质检器 — 100% pure Python 3.12 stdlib.

## Features / 功能特性

- **Compile Chapters to WebVTT (`compile_chapters_vtt`)**: Converts JSON chapter arrays (accepting `start`/`start_ms`/`start_time` plus optional `end` or `total_duration`) into clean, standard `WEBVTT` chapter tracks.
- **Parse WebVTT Chapters (`parse_chapters_vtt`)**: Extracts chapter cue identifiers, millisecond ranges, durations, and titles from existing `WEBVTT` content.
- **Timeline Overlap & Gap Audit (`lint_chapter_track`)**: Checks monotonic ordering, zero/negative durations, out-of-bounds end times, cue overlaps, unexpected gaps, and blank/duplicate titles.
- **Auto-Repair Timeline (`normalize_chapter_timeline`)**: Sorts chapters by start time, snaps tiny gaps or overlaps to contiguous boundaries, clamps to `total_duration`, and emits repaired `WEBVTT`.

## MCP Tools / 工具清单

| Tool | Description (EN / ZH) |
| --- | --- |
| `compile_chapters_vtt` | Compile JSON chapter definitions into a valid WebVTT chapter track / 将 JSON 章节列表编译为标准 WebVTT 章节轨 |
| `parse_chapters_vtt` | Parse a WebVTT chapter track into structured JSON cues / 解析 WebVTT 章节轨为结构化 JSON 数据 |
| `lint_chapter_track` | Audit monotonic order, bounds, overlaps, gaps, and titles / 质检章节单调性、越界、重叠、空洞与标题 |
| `normalize_chapter_timeline` | Auto-sort and heal overlaps/gaps into contiguous chapters / 自动排序并修复重叠或空洞为连续章节轨 |

## CLI Usage / 命令行用法

```bash
python -m src.audio_chapter_vtt --list-tools
python -m src.audio_chapter_vtt --tool compile_chapters_vtt --args '{"chapters":[{"start":"00:00","title":"Intro"}],"total_duration":"05:00"}'
```

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
