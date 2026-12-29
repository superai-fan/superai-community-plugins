# Pure-Python Biquad Peaking/Shelf Audio EQ (`wav-eq-biquad`)

纯 Python 双二阶参量均衡与高通滤波器 — 100% pure Python 3.12 stdlib using `wave`, `struct`, and `math`.

## Features / 功能特性

- **RBJ Biquad Filter Bank (`apply_biquad_eq_wav`)**: Applies ordered chains of `highpass`, `lowpass`, `lowshelf`, `highshelf`, and `peaking` RBJ biquad filters to 16-bit or 24-bit PCM WAV files with optional clip guard / headroom limiting.
- **Frequency Response Table (`compute_eq_response`)**: Computes exact complex transfer-function magnitude (dB) and phase (degrees) across user-specified or logarithmic frequency grids.
- **Voice EQ Presets (`list_eq_presets`)**: Built-in speech/podcast chains (rumble cut, warm broadcast, clarity presence, de-mud).
- **Audio Analysis (`analyze_wav_band_energy`)**: Measures RMS dBFS, peak dBFS, DC offset, and relative band energy (low / mid / high) before or after EQ.

## MCP Tools / 工具清单

| Tool | Description (EN / ZH) |
| --- | --- |
| `apply_biquad_eq_wav` | Apply a multi-band RBJ biquad EQ chain to a WAV file with clip guard / 对 WAV 文件应用多段双二阶 EQ 滤波链并防削波 |
| `compute_eq_response` | Compute magnitude (dB) and phase (deg) frequency response for EQ bands / 计算 EQ 滤波器组的幅频与相频响应表 |
| `list_eq_presets` | Return built-in speech/podcast EQ preset chains / 获取内置人声与播客均衡预设 |
| `analyze_wav_band_energy` | Measure peak/RMS dBFS, DC offset, and band energies of a WAV file / 分析 WAV 峰值、有效值、直流偏置与频段能量 |

## CLI Usage / 命令行用法

```bash
python -m src.wav_eq_biquad --list-tools
python -m src.wav_eq_biquad --tool list_eq_presets --args '{}'
```

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
