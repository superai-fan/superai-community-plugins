# Subtitle Speaker-Label & Hearing-A11y QA (`sub-speaker-tag`)

无障碍字幕说话人标注与音效提示质检器 — 100% pure Python 3.12 stdlib.

## Features / 功能特性

- **SDH Accessibility Audit (`audit_sdh_subtitles`)**: Inspects SRT/WebVTT tracks for consistent speaker prefix style (`[Speaker]` vs `SPEAKER:`), unclosed italics (`<i>...</i>`), inconsistent non-speech audio cues (`[music]`, `(laughter)`), and missing turn dashes on multi-speaker cues.
- **Speaker Registry Extraction (`extract_speaker_inventory`)**: Lists every detected speaker label, normalized alias conflicts (e.g., `DR. LEE` vs `Dr. Lee`), and cue counts.
- **Sound-Effect Cue Extractor (`extract_audio_cues`)**: Collects bracketed and parenthesized non-speech descriptions with timestamps and style counts.
- **Label Normalization (`normalize_speaker_labels`)**: Standardizes speaker tags into canonical `[Speaker]` or `SPEAKER:` style and bracketed lowercase audio cues `[music]`.

## MCP Tools / 工具清单

| Tool | Description (EN / ZH) |
| --- | --- |
| `audit_sdh_subtitles` | Audit SDH/CC subtitles for speaker labels, sound cues, italics, and turn dashes / 全面质检无障碍字幕说话人、音效、斜体与对话短横线 |
| `extract_speaker_inventory` | Extract detected speaker names and flag casing/format variants / 提取说话人列表并标记大小写或格式冲突 |
| `extract_audio_cues` | List non-speech audio description cues with timestamps / 提取带时间戳的非语音音效提示 |
| `normalize_speaker_labels` | Normalize speaker tags and sound cues into a consistent SDH style / 统一规范化说话人标签与音效提示格式 |

## CLI Usage / 命令行用法

```bash
python -m src.sub_speaker_tag --list-tools
python -m src.sub_speaker_tag --tool audit_sdh_subtitles --args '{"subtitle":""}'
```

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
