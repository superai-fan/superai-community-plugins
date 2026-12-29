# WAV Silence Trim / WAV 静音裁剪与响度分析

[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](https://github.com/superai-fan)

- **Plugin ID**: `superai-wav-silence-trim`
- **Category**: `语音与音频`
- **Execution Mode**: `local_bridge`
- **Compatibility**: `superai`, `mcp`, `SuperAI`
- **Homepage**: [https://superai.fan/plugins/wav-silence-trim](https://superai.fan/plugins/wav-silence-trim)

## Overview / 概述

**WAV Silence Trim** is a pure-Python 3.12 stdlib PCM WAV analyzer and processor built on `wave`, `struct`, and `math`. It inspects loudness (RMS/Peak dBFS, crest factor, DC offset, clipping), detects silence segments, computes non-destructive trim plans, and applies silence trimming, peak normalization, and linear fade-in/out without external binaries or third-party packages.

**WAV 静音裁剪与响度分析**是一款纯 Python 3.12 标准库 PCM WAV 音频分析与处理插件，基于 `wave`、`struct` 与 `math` 实现，支持 RMS/峰值 dBFS 响度统计、直流偏移与削波检测、静音片段识别、非破坏性裁剪规划、静音裁剪、峰值归一化与线性淡入淡出，零外部依赖。

## Tools / 工具列表

| Tool Name | Purpose |
|---|---|
| `analyze_wav` | Measure WAV header info, RMS/Peak dBFS, crest factor, DC offset, clipping count, and silence ranges. |
| `plan_wav_trim` | Generate a non-destructive edge or full-track silence trim plan with padding and duration savings. |
| `process_wav` | Apply trimming, peak normalization, and fade-in/fade-out and write a new PCM WAV file. |

## CLI Usage / 命令行用法

```bash
python src/wav_silence_trim.py --list-tools
python src/wav_silence_trim.py --tool analyze_wav --args '{"input_path":"sample.wav","threshold_db":-40}'
```

## Supported PCM Bit Depths / 支持位深

- 8-bit unsigned PCM
- 16-bit signed little-endian PCM
- 24-bit signed little-endian PCM
- 32-bit signed little-endian PCM

## License / 许可证

Released under the MIT License. Maintained by the [SuperAI Open-Source Community](https://github.com/superai-fan) ([https://superai.fan](https://superai.fan)).
