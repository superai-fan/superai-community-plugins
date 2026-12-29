# Pure-Python Autocorrelation Pitch Tracker (`wav-pitch-detect`)

纯 Python 自相关基频检测与音高标定器 — 100% pure Python 3.12 stdlib using `wave`, `struct`, and `math`.

## Features / 功能特性

- **Windowed Pitch Tracking (`track_wav_pitch`)**: Runs normalized autocorrelation with parabolic peak interpolation across framed PCM WAV audio, reporting per-frame F0 (Hz), nearest musical note, cents deviation, confidence, and overall voiced-frame ratio.
- **Single-Note Tuner (`estimate_dominant_pitch`)**: Estimates the dominant fundamental pitch and tuning offset of a sustained vocal or instrument recording.
- **Frequency-to-Note Converter (`freq_to_musical_note`)**: Maps any frequency in Hz to MIDI number, note name (e.g., `A4`), target frequency, and cents deviation with configurable reference `A4`.
- **Note-to-Frequency Helper (`note_to_freq_hz`)**: Converts scientific pitch notation (e.g., `C4`, `F#3`, `Bb5`) to Hz.

## MCP Tools / 工具清单

| Tool | Description (EN / ZH) |
| --- | --- |
| `track_wav_pitch` | Track frame-by-frame F0 Hz, musical notes, cents, and voiced ratio in a WAV file / 逐帧追踪 WAV 基频、音名、音分偏差与有声帧占比 |
| `estimate_dominant_pitch` | Estimate dominant pitch and tuning accuracy of a WAV clip / 估算 WAV 音频的主导基频与音准偏差 |
| `freq_to_musical_note` | Convert a frequency in Hz to MIDI note, name, and cents offset / 将频率 Hz 映射为 MIDI 编号、音名与音分偏差 |
| `note_to_freq_hz` | Convert scientific pitch notation (e.g. `A4`) to Hz / 将科学音名（如 `A4`）换算为频率 Hz |

## CLI Usage / 命令行用法

```bash
python -m src.wav_pitch_detect --list-tools
python -m src.wav_pitch_detect --tool freq_to_musical_note --args '{"freq_hz":440.0}'
```

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
