---
name: superai-voice-input
description: Clean-room WAV audio inspector, energy-based VAD speech segmenter, SenseVoice/Whisper-compatible ASR request builder, and SRT/VTT caption formatter.
license: MIT
category: voice-audio
---

# SuperAI Voice Input / SuperAI 语音输入转写引擎

## When to Use / 触发场景

语音输入、音频转文字、SenseVoice/Whisper 接入、VAD 静音切分、SRT/WebVTT 字幕生成

## CLI & Tool Dispatch / 调用规范

List available tool schemas:

```bash
python -m src.voice_input --list-tools
```

Execute a tool action with JSON arguments:

```bash
python -m src.voice_input --tool <tool_name> --args '{}'
```

## Safety & Clean-Room Boundaries / 安全边界

- 100% pure Python standard library (`Python 3.11+`), zero third-party telemetry or hidden network calls.
- Compatible with **SuperAI**, **MCP**, and **SKILL.md** workflows under the **MIT License**.
