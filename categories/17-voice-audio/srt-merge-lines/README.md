# Over-Fragmented Subtitle Cue Consolidator (`srt-merge-lines`)

碎裂短字幕智能合并与停顿平滑器 — 100% pure Python 3.12 stdlib.

## Features / 功能特性

- **Smart Cue Consolidation (`merge_short_cues`)**: Joins fragmented same-sentence SRT/WebVTT cues into balanced readable lines respecting max duration, max characters, max CPS, pause-gap threshold, terminal punctuation, and speaker-tag switches.
- **Fragmentation Audit (`detect_fragmented_cues`)**: Quantifies rapid-fire short cues, mid-sentence splits, and micro-pauses before merging.
- **CJK/Latin-Aware Joining**: Automatically avoids extra spaces between Chinese characters while keeping natural spacing between Latin words.
- **Before/After Readability Comparison (`compare_consolidation_stats`)**: Reports cue reduction ratio, mean duration lift, and max CPS before vs after consolidation.

## MCP Tools / 工具清单

| Tool | Description (EN / ZH) |
| --- | --- |
| `merge_short_cues` | Merge fragmented ASR subtitle cues within duration/CPS/speaker bounds / 在时长/CPS/说话人约束下智能合并碎裂字幕 |
| `detect_fragmented_cues` | Detect overly short or mid-sentence-split subtitle cues / 检测过短与句中断开的碎裂字幕条目 |
| `compare_consolidation_stats` | Compare cue counts, mean duration, and CPS before vs after merging / 对比合并前后的条数、均时长与 CPS 指标 |
| `smooth_cue_pauses` | Smooth tiny gaps between consecutive cues without merging text / 仅平滑极短停顿间隙而不合并正文 |

## CLI Usage / 命令行用法

```bash
python -m src.srt_merge_lines --list-tools
python -m src.srt_merge_lines --tool detect_fragmented_cues --args '{"subtitle":""}'
```

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
