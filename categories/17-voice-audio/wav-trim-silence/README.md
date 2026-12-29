# Pure-Python WAV Auto-Split by Silence (`wav-trim-silence`)

纯 Python WAV 静音切段与片段清单器 — 100% pure Python 3.12 stdlib using `wave`, `struct`, and `math`.

## Features / 功能特性

- **Non-Destructive Speech Segmentation (`detect_speech_segments`)**: Scans 8/16/24-bit PCM WAV files with windowed RMS dBFS thresholding to emit speech-segment manifests with configurable padding margins, minimum speech duration, and minimum silence duration.
- **Silence Interval Map (`detect_silence_intervals`)**: Returns all silence spans with timestamps, durations, and total silence percentage.
- **Trimmed WAV Export (`export_trimmed_segments`)**: Materializes detected speech segments into numbered WAV files inside a caller-specified output directory.
- **Adaptive Threshold Hint (`suggest_silence_threshold`)**: Estimates the ambient noise floor from the lowest-energy windows and recommends an optimal silence threshold dBFS.

## MCP Tools / 工具清单

| Tool | Description (EN / ZH) |
| --- | --- |
| `detect_speech_segments` | Detect non-destructive speech segment boundaries by RMS silence / 基于 RMS 静音检测生成语音片段清单 |
| `detect_silence_intervals` | Return silence spans and overall silence ratio of a WAV file / 输出 WAV 静音区间表与静音占比 |
| `export_trimmed_segments` | Export detected speech segments as individual WAV clips / 按切段清单导出独立 WAV 片段文件 |
| `suggest_silence_threshold` | Estimate noise floor and suggest an RMS silence threshold dBFS / 估算环境底噪并推荐静音阈值 |

## CLI Usage / 命令行用法

```bash
python -m src.wav_trim_silence --list-tools
python -m src.wav_trim_silence --tool suggest_silence_threshold --args '{"input_path":"sample.wav"}'
```

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
