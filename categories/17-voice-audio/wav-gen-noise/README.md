# Pure-Python White/Pink/Brown Noise WAV (`wav-gen-noise`)

纯 Python 白噪粉噪棕噪专注音 WAV 合成器 — 100% pure Python 3.12 stdlib using `wave`, `struct`, `math`, and `random`.

## Features / 功能特性

- **Deterministic Focus Noise WAV (`generate_noise_wav`)**: Generates `white`, Voss-McCartney `pink`, or leaky-integrated `brown` noise in mono or stereo 16-bit PCM WAV with reproducible seeds, target RMS/peak headroom, and smooth fade-in/out envelopes.
- **Noise Color Blending (`mix_noise_layers_wav`)**: Blends weighted white/pink/brown layers into a single custom ambient soundscape WAV.
- **Spectral Tilt Estimator (`measure_noise_tilt`)**: Computes lag-1 autocorrelation and low/high finite-difference energy ratio to verify expected noise color slope.
- **Focus Presets (`list_noise_presets`)**: Built-in ambient recipes (`deep_focus`, `soft_rain`, `studio_floor`, `warm_brown`).

## MCP Tools / 工具清单

| Tool | Description (EN / ZH) |
| --- | --- |
| `generate_noise_wav` | Synthesize seeded white, pink, or brown noise to a PCM WAV file / 合成可复现的白噪、粉噪或棕噪 WAV 文件 |
| `mix_noise_layers_wav` | Blend multiple noise colors with custom weights into one WAV / 按权重混合多种噪音色生成定制专注音 WAV |
| `measure_noise_tilt` | Measure peak/RMS dBFS, lag-1 correlation, and spectral tilt proxy / 测量噪声 WAV 的电平、自相关与频谱倾斜特征 |
| `list_noise_presets` | Return built-in focus and masking noise presets / 获取内置专注与遮蔽音效预设 |

## CLI Usage / 命令行用法

```bash
python -m src.wav_gen_noise --list-tools
python -m src.wav_gen_noise --tool list_noise_presets --args '{}'
```

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
