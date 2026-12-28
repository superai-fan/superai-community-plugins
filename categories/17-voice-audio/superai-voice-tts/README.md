# SuperAI Voice TTS / SuperAI 语音朗读合成引擎

[![License: MIT](https://img.shields.io/badge/License-MIT-black.svg?style=flat-square)](./LICENSE)
[![SuperAI Plugin](https://img.shields.io/badge/SuperAI-Native%20Core%20Plugin-111111.svg?style=flat-square)](./superai-plugin.json)
[![Website](https://img.shields.io/badge/Website-superai.fan-000000.svg?style=flat-square)](https://superai.fan)

- **English**: Clean-room bilingual sentence chunker, multi-voice preset router, OpenAI-compatible TTS payload builder, and offline WAV chime synthesizer.
- **中文**: 净室双语长文本断句切分器、多音色预设路由、兼容标准接口的 TTS 合成请求构建及离线 WAV 提示音生成引擎。
- **Official Category / 官方分类**: `voice-audio` (语音与音频)
- **Compat / 兼容协议**: `superai`, `mcp`, `skill_md`

## Quick Start / 快速使用

```bash
python -m src.voice_tts --list-tools
pytest -q
```

See [`SKILL.md`](./SKILL.md) for agent integration instructions and [`superai-plugin.json`](./superai-plugin.json) for manifest metadata.

## Links & License

- Official Portal: [https://superai.fan](https://superai.fan)
- Official Plugin Registry: [https://github.com/superai-fan/superai-plugin-registry](https://github.com/superai-fan/superai-plugin-registry)
- License: [MIT](./LICENSE)
