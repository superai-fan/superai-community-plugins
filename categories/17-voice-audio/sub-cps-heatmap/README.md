# Subtitle Reading-Speed Heatmap & QA (`sub-cps-heatmap`)

字幕阅读速度分布热力与超速标红器 — 100% pure Python 3.12 stdlib, zero CDN, zero JavaScript.

## Features / 功能特性

- **Per-Cue Reading Speed (`analyze_subtitle_cps`)**: Computes CPS (characters per second) and WPM across SRT or WebVTT subtitles with p50/p90/p95/max percentiles and severity buckets (`comfort`, `brisk`, `warning`, `critical`).
- **Standalone SVG Speed Heatmap (`render_cps_heatmap_svg`)**: Renders color-coded timeline heatmaps with a target CPS dashed line, per-cue tooltips (`<title>`), and light/dark themes.
- **Fast-Cue Hotspot List (`find_fast_cues`)**: Extracts all cues exceeding the target CPS threshold along with minimum recommended extra duration (ms).
- **Platform Preset Benchmarks (`compare_cps_presets`)**: Scores a subtitle track against `netflix_en`, `netflix_zh`, `youtube_standard`, and `kids_easy` CPS limits.

## MCP Tools / 工具清单

| Tool | Description (EN / ZH) |
| --- | --- |
| `analyze_subtitle_cps` | Compute per-cue CPS/WPM and percentile stats for SRT/VTT subtitles / 计算字幕逐条 CPS/WPM 及分位统计 |
| `render_cps_heatmap_svg` | Render a zero-CDN standalone SVG reading-speed heatmap / 渲染零外部依赖的纯 SVG 字幕阅读速度热力图 |
| `find_fast_cues` | Flag cues exceeding max CPS with recommended extension time / 标红超速字幕并给出建议延长毫秒数 |
| `compare_cps_presets` | Evaluate a subtitle track against multiple platform CPS standards / 对照多平台字幕阅读速度规范打分 |

## CLI Usage / 命令行用法

```bash
python -m src.sub_cps_heatmap --list-tools
python -m src.sub_cps_heatmap --tool analyze_subtitle_cps --args '{"subtitle":""}'
```

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
