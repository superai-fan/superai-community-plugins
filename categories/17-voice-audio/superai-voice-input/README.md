# SuperAI Voice Input / SuperAI 语音输入转写引擎

[![License: MIT](https://img.shields.io/badge/License-MIT-black.svg?style=flat-square)](./LICENSE)
[![SuperAI Plugin](https://img.shields.io/badge/SuperAI-Native%20Core%20Plugin-111111.svg?style=flat-square)](./superai-plugin.json)
[![Website](https://img.shields.io/badge/Website-superai.fan-000000.svg?style=flat-square)](https://superai.fan)

- **English**: Clean-room WAV audio inspector, energy-based VAD speech segmenter, SenseVoice/Whisper-compatible ASR request builder, and SRT/VTT caption formatter.
- **中文**: 净室纯标准库音频检测、能量 VAD 语音切片、兼容 SenseVoice/Whisper 的本地与云端语音转写请求构建及 SRT/VTT 字幕格式化引擎。
- **Official Category / 官方分类**: `voice-audio` (语音与音频)
- **Compat / 兼容协议**: `superai`, `mcp`, `skill_md`

## Quick Start / 快速使用

```bash
python -m src.voice_input --list-tools
pytest -q
```

See [`SKILL.md`](./SKILL.md) for agent integration instructions and [`superai-plugin.json`](./superai-plugin.json) for manifest metadata.

## Links & License

- Official Portal: [https://superai.fan](https://superai.fan)
- Official Plugin Registry: [https://github.com/superai-fan/superai-plugin-registry](https://github.com/superai-fan/superai-plugin-registry)
- License: [MIT](./LICENSE)
