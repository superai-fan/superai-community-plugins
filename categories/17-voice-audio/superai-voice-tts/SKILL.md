---
name: superai-voice-tts
description: Clean-room bilingual sentence chunker, multi-voice preset router, OpenAI-compatible TTS payload builder, and offline WAV chime synthesizer.
license: MIT
category: voice-audio
---

# SuperAI Voice TTS / SuperAI 语音朗读合成引擎

## When to Use / 触发场景

文本朗读、长文本语音合成切分、音色预设选择、离线 WAV 音频测试

## CLI & Tool Dispatch / 调用规范

List available tool schemas:

```bash
python -m src.voice_tts --list-tools
```

Execute a tool action with JSON arguments:

```bash
python -m src.voice_tts --tool <tool_name> --args '{}'
```

## Safety & Clean-Room Boundaries / 安全边界

- 100% pure Python standard library (`Python 3.11+`), zero third-party telemetry or hidden network calls.
- Compatible with **SuperAI**, **MCP**, and **SKILL.md** workflows under the **MIT License**.
