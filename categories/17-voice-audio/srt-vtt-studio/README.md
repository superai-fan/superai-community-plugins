# SRT VTT Studio / SRT/WebVTT 字幕转换工坊

[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](https://github.com/superai-fan)

- **Plugin ID**: `superai-srt-vtt-studio`
- **Category**: `语音与音频`
- **Execution Mode**: `cloud_mcp`
- **Compatibility**: `superai`, `mcp`, `SuperAI`
- **Homepage**: [https://superai.fan/plugins/srt-vtt-studio](https://superai.fan/plugins/srt-vtt-studio)

## Overview / 概述

**SRT VTT Studio** converts subtitles bidirectionally between SRT, WebVTT, plain text, and structured JSON. It also provides timestamp shifting and speed stretching, CJK-aware line-wrap balancing, and time-overlap bilingual track merging in pure Python 3.12 stdlib.

**SRT/WebVTT 字幕转换工坊**提供 SRT、WebVTT、纯文本与 JSON 字幕的双向转换能力，内置时间轴平移/倍速拉伸、兼容中日韩全角宽度的换行均衡优化与基于时间重叠的双语字幕合并，纯 Python 3.12 标准库实现。

## Tools / 工具列表

| Tool Name | Purpose |
|---|---|
| `convert_subtitles` | Convert between `srt`, `vtt`, `json`, and `text` formats with auto-detection. |
| `retime_subtitles` | Shift subtitle cues by `offset_ms` and/or stretch by `scale` factor. |
| `wrap_subtitle_lines` | Optimize cue line wrapping with CJK display-width awareness. |
| `merge_bilingual_subtitles` | Merge primary and secondary tracks into a single bilingual subtitle track. |

## CLI Usage / 命令行用法

```bash
python src/srt_vtt_studio.py --list-tools
python src/srt_vtt_studio.py --tool convert_subtitles --args '{"source":"1\n00:00:01,000 --> 00:00:03,000\nHello","output_format":"vtt"}'
```

## License / 许可证

Released under the MIT License. Maintained by the [SuperAI Open-Source Community](https://github.com/superai-fan) ([https://superai.fan](https://superai.fan)).
