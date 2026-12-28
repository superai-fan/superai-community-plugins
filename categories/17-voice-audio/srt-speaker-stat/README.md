# SRT/VTT Multi-Speaker Talk-Time Analytics (`srt-speaker-stat`)

字幕多说话人发言时长与轮转分析器 — 100% pure Python 3.12 stdlib.

## Features / 功能特性

- **Speaker Talk-Time Breakdown (`analyze_speaker_talk_time`)**: Parses `[Speaker]` and `SPEAKER:` prefixes across SRT/WebVTT cues, computing total seconds, talk-time share %, turn count, words/units spoken, average turn length, and Gini balance coefficient.
- **Turn-Transition Matrix (`build_turn_matrix`)**: Counts directed speaker-to-speaker handoffs (`Host -> Guest`) and detects rapid-switch/interruption events below a gap threshold.
- **Longest Monologue Finder (`find_longest_monologues`)**: Merges consecutive cues by the same speaker to surface the longest uninterrupted speaking stretches.
- **Markdown Analytics Report (`render_speaker_report_md`)**: Emits a crisp shareable Markdown summary table with balance verdict.

## MCP Tools / 工具清单

| Tool | Description (EN / ZH) |
| --- | --- |
| `analyze_speaker_talk_time` | Compute per-speaker duration, share %, WPM, and Gini balance score / 统计各说话人发言时长、占比、语速与均衡度 |
| `build_turn_matrix` | Build speaker handoff matrix and count rapid-switch interruptions / 构建轮转切换矩阵并统计快速切换次数 |
| `find_longest_monologues` | Find longest uninterrupted speaking stretches per speaker / 查找各说话人最长的连续发言片段 |
| `render_speaker_report_md` | Render a concise Markdown speaker analytics report / 输出 Markdown 格式的说话人分析报告 |

## CLI Usage / 命令行用法

```bash
python -m src.srt_speaker_stat --list-tools
python -m src.srt_speaker_stat --tool analyze_speaker_talk_time --args '{"subtitle":""}'
```

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
