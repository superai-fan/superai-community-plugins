# Subtitle Timestamp Overlap & Gap Fixer (`srt-overlap-fix`)

字幕时间轴重叠冲突与极短间隙自动修复器 — 100% pure Python 3.12 stdlib.

## Features / 功能特性

- **Overlap & Conflict Repair (`fix_subtitle_timings`)**: Resolves overlapping SRT/WebVTT cues using `trim_previous`, `push_next`, or `midpoint` strategies, enforces minimum cue duration, and snaps micro-gaps below a configurable threshold.
- **Timeline Conflict Audit (`audit_subtitle_overlaps`)**: Reports overlaps, out-of-order starts, zero/negative durations, short cues, and micro-gaps without mutating the input.
- **Micro-Gap Snapper (`snap_micro_gaps`)**: Closes tiny distracting gaps (e.g., 10–120 ms) between consecutive cues for smoother playback.
- **Repair Summary Diff (`diff_subtitle_timings`)**: Compares original vs repaired subtitle text cue-by-cue with exact millisecond shifts.

## MCP Tools / 工具清单

| Tool | Description (EN / ZH) |
| --- | --- |
| `fix_subtitle_timings` | Repair overlaps, enforce min durations, and snap micro-gaps / 修复字幕重叠、保底最小时长并吸附极短间隙 |
| `audit_subtitle_overlaps` | Detect overlaps, non-monotonic starts, micro-gaps, and short cues / 审计字幕时间轴重叠、乱序、极短间隙与短条目 |
| `snap_micro_gaps` | Snap gaps below a threshold between consecutive cues / 吸附相邻字幕间低于阈值的极短间隙 |
| `diff_subtitle_timings` | Compare before/after subtitle tracks cue-by-cue / 对比修复前后字幕条目的毫秒级偏移差异 |

## CLI Usage / 命令行用法

```bash
python -m src.srt_overlap_fix --list-tools
python -m src.srt_overlap_fix --tool audit_subtitle_overlaps --args '{"subtitle":""}'
```

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
