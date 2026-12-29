# Speaker Diarization Formatter / 说话人分离与字幕格式化器

Pure-Python 3.12 stdlib parser, turn-merger, talk-time analyzer, and formatter for WebVTT, SRT, and speaker-tagged transcripts.
纯 Python 3.12 标准库 WebVTT/SRT/说话人日志解析、连续发言合并、发言时长占比与字幕导出插件。

- Homepage: <https://superai.fan/plugins/speaker-diarize-fmt>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Multi-Format Parsing**: Parses WebVTT (`<v Speaker>`), SRT cues, and raw `[HH:MM:SS] Speaker: text` logs into normalized millisecond-timed segments.
  **多格式解析**：支持 WebVTT、SRT 及带时间戳的原始说话人日志解析。
- **Same-Speaker Turn Merging**: Collapses consecutive cues from the same speaker when the silence gap stays within `max_gap_ms`.
  **连续发言合并**：在指定静音间隔阈值内合并同一说话人的相邻片段。
- **Talk-Time & Interruption Stats**: Calculates per-speaker duration, word counts, speaking share percentages, and overlapping interruption counts.
  **发言占比与打断统计**：计算每位参与者的发言时长、字词数、占比与时间戳重叠打断次数。
- **Markdown / JSON / SRT Export**: Exports clean formatted transcripts and valid SRT subtitles.
  **多格式导出**：输出结构化 Markdown、JSON 或标准 SRT 字幕文件。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `parse_diarized_transcript` | Parse WebVTT, SRT, or raw speaker logs into timed segments. |
| `merge_speaker_turns` | Merge consecutive segments from the same speaker within a gap threshold. |
| `analyze_talk_time` | Compute talk-time share, segment counts, word counts, and interruptions. |
| `rename_speakers` | Remap diarization labels (e.g., `SPEAKER_00` -> `Alice`) cleanly. |
| `export_formatted_transcript` | Export segments as Markdown, JSON, or valid SRT captions. |

## CLI Usage / 命令行用法

```bash
python -m src.speaker_diarize_fmt --list-tools
python -m src.speaker_diarize_fmt --tool parse_diarized_transcript --args '{"content": "00:00:01,000 --> 00:00:04,000\nAlice: Welcome everyone.", "fmt": "srt"}'
```

## Python API Example / Python 调用示例

```python
from src.speaker_diarize_fmt import handle_tool

out = handle_tool(
    "parse_diarized_transcript",
    {"content": "WEBVTT\n\n00:00:01.000 --> 00:00:03.500\n<v Alice>Hello team.</v>", "fmt": "vtt"},
)
print(out["ok"], out["result"]["segment_count"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
