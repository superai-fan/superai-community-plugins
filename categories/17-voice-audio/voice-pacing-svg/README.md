# Speech Cadence & Pause Heatmap SVG Lab (`voice-pacing-svg`)

口播语速波动与停顿热力纯 SVG 工坊 — 100% pure Python 3.12 stdlib, zero CDN, zero JavaScript.

## Features / 功能特性

- **Windowed Cadence Analyzer (`analyze_speech_cadence`)**: Accepts SRT/WebVTT text or timed JSON segment lists and computes per-window WPM/CPM, pause density, pacing variance, and rush/drag flags.
- **Standalone SVG Heatmap (`render_pacing_heatmap_svg`)**: Renders crisp light- or dark-theme SVG visualizations combining a pacing heatmap ribbon, speed curve, target band, and pause-density strip.
- **Rush & Stall Hotspot Finder (`find_pacing_outliers`)**: Lists the fastest ("rushed") and slowest ("dragging") windows with actionable delivery cues.
- **Compact Text Summary (`summarize_cadence_profile`)**: Classifies overall delivery tempo (`calm`, `balanced`, `brisk`, `rushed`) with key quantiles.

## MCP Tools / 工具清单

| Tool | Description (EN / ZH) |
| --- | --- |
| `analyze_speech_cadence` | Compute windowed WPM/CPM speaking rate and pause density metrics / 计算分窗 WPM/CPM 语速与停顿密度 |
| `render_pacing_heatmap_svg` | Render a standalone zero-CDN SVG speech cadence & pause heatmap / 渲染零外部依赖的纯 SVG 语速与停顿热力图 |
| `find_pacing_outliers` | Flag rushed and dragging speaking-rate windows / 定位过快与过慢的语速异常窗口 |
| `summarize_cadence_profile` | Classify overall speech tempo and stability quantiles / 评估整体语速风格与稳定性分位 |

## CLI Usage / 命令行用法

```bash
python -m src.voice_pacing_svg --list-tools
python -m src.voice_pacing_svg --tool summarize_cadence_profile --args '{"segments":[{"start":0,"end":5,"text":"hello world"}]}'
```

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
