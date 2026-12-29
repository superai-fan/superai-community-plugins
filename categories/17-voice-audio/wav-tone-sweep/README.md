# Pure-Python Chirp, Sine & Test-Tone WAV (`wav-tone-sweep`)

纯 Python 扫频与音频测试信号 WAV 合成器 — 100% pure Python 3.12 stdlib using `wave`, `struct`, and `math`.

## Features / 功能特性

- **Linear & Log Frequency Sweeps (`generate_sweep_wav`)**: Generates smooth phase-continuous linear or logarithmic sine chirps from `start_hz` to `end_hz` with edge fades and target peak dBFS.
- **DTMF Dual-Tone Generator (`generate_dtmf_wav`)**: Encodes digits `0–9`, `*`, `#`, `A–D` into standard ITU-T dual-tone multi-frequency calibration WAV clips with configurable tone and gap durations.
- **Stereo L/R ID Check (`generate_stereo_id_wav`)**: Emits distinct left-channel (440 Hz), right-channel (660 Hz), and center-phase (550 Hz) calibration bursts to verify speaker cabling and polarity.
- **Single-Tone THD Sanity Check (`measure_tone_thd`)**: Uses Goertzel/DFT bins at fundamental `f0` and harmonics `2f0..5f0` to estimate Total Harmonic Distortion (THD %) and THD in dB.

## MCP Tools / 工具清单

| Tool | Description (EN / ZH) |
| --- | --- |
| `generate_sweep_wav` | Synthesize linear or logarithmic sine-sweep WAV test signals / 合成线性或对数正弦扫频 WAV 测试信号 |
| `generate_dtmf_wav` | Generate DTMF dual-tone sequences into a PCM WAV file / 生成标准 DTMF 双音多频序列 WAV |
| `generate_stereo_id_wav` | Create a stereo L/R/center calibration ID test WAV / 生成立体声左/右/中声道校准测试 WAV |
| `measure_tone_thd` | Estimate THD % and harmonic levels at `f0..5f0` using pure DFT bins / 使用纯 DFT 计算单音基波及谐波失真 THD |

## CLI Usage / 命令行用法

```bash
python -m src.wav_tone_sweep --list-tools
python -m src.wav_tone_sweep --tool generate_dtmf_wav --args '{"digits":"123","output_path":"dtmf.wav"}'
```

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
