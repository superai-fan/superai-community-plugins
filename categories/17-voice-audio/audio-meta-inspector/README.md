# Audio Meta Inspector / 音频容器元数据质检器

[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](https://github.com/superai-fan)

- **Plugin ID**: `superai-audio-meta-inspector`
- **Category**: `语音与音频`
- **Execution Mode**: `local_bridge`
- **Compatibility**: `superai`, `mcp`, `dsh`
- **Homepage**: [https://superai.fan/plugins/audio-meta-inspector](https://superai.fan/plugins/audio-meta-inspector)

## Overview / 概述

**Audio Meta Inspector** parses audio container headers directly in pure Python 3.12 stdlib (`struct`, `base64`, `pathlib`) without external codecs or binaries. It supports WAV RIFF, FLAC STREAMINFO, MP3/ID3v2 frames and tags, and Ogg Vorbis/Opus identification pages, emitting normalized metadata and automated QC warnings.

**音频容器元数据质检器**基于纯 Python 3.12 标准库解析音频容器头部字节，覆盖 WAV RIFF、FLAC STREAMINFO、MP3/ID3v2 标签与帧头以及 Ogg Vorbis/Opus 识别页，输出统一元数据与自动化质检告警，无需 ffmpeg 等外部依赖。

## Tools / 工具列表

| Tool Name | Purpose |
|---|---|
| `inspect_audio_bytes` | Parse base64-encoded audio container header bytes and report format metadata plus QC warnings. |
| `inspect_audio_file` | Read bounded header bytes from a local audio file and inspect format, duration, tags, and QC health. |
| `batch_inspect_audio` | Summarize format breakdown, total duration, and QC issues across multiple local files. |

## CLI Usage / 命令行用法

```bash
python src/audio_meta_inspector.py --list-tools
python src/audio_meta_inspector.py --tool inspect_audio_file --args '{"file_path":"recording.wav"}'
```

## License / 许可证

Released under the MIT License. Maintained by the [SuperAI Open-Source Community](https://github.com/superai-fan) ([https://superai.fan](https://superai.fan)).
