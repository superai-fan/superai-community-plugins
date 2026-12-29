# Pure-Python WAV Mains Hum & DC Notch Lab (`wav-highpass-hum`)

纯 Python WAV 电源交流哼声陷波与直流去除器 — 100% pure Python 3.12 stdlib using `wave`, `struct`, and `math`.

## Features / 功能特性

- **50/60 Hz Hum Detection (`detect_mains_hum`)**: Uses pure Goertzel DFT bins at 50/60 Hz and their harmonics (up to 4th harmonic) to identify dominant electrical hum frequency and relative energy in dB.
- **Cascaded Notch + DC Highpass Cleanup (`remove_mains_hum_wav`)**: Applies a DC-blocking highpass biquad plus sharp RBJ biquad notch filters across the fundamental and harmonics, preserving voice clarity and returning attenuation metrics.
- **DC Offset Removal (`remove_dc_offset_wav`)**: Centers PCM waveforms around zero with exact before/after DC-offset measurements.
- **Notch Response Preview (`preview_notch_attenuation`)**: Computes exact transfer-function attenuation (dB) at fundamental and neighboring frequencies for filter QA.

## MCP Tools / 工具清单

| Tool | Description (EN / ZH) |
| --- | --- |
| `remove_mains_hum_wav` | Remove 50/60 Hz mains hum, harmonics, and DC offset from a WAV file / 消除 WAV 中的 50/60 Hz 工频哼声、谐波及直流偏置 |
| `detect_mains_hum` | Detect dominant 50 Hz vs 60 Hz hum energy via Goertzel DFT / 使用 Goertzel 检测 50 Hz 与 60 Hz 工频哼声能量 |
| `remove_dc_offset_wav` | Subtract DC offset from a PCM WAV file / 消除 PCM WAV 文件的直流偏置 |
| `preview_notch_attenuation` | Preview RBJ notch filter attenuation (dB) around target Hz / 预览 RBJ 陷波滤波器在目标频率附近的衰减曲线 |

## CLI Usage / 命令行用法

```bash
python -m src.wav_highpass_hum --list-tools
python -m src.wav_highpass_hum --tool preview_notch_attenuation --args '{"sample_rate":16000,"hum_hz":60}'
```

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
