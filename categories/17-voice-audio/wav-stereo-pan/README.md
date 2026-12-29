# Pure-Python WAV Constant-Power Pan & Mix (`wav-stereo-pan`)

纯 Python WAV 等功率声像定位与多轨混音 — 100% pure Python 3.12 stdlib using `wave`, `struct`, and `math`.

## Features / 功能特性

- **Constant-Power Stereo Panning (`pan_wav_stereo`)**: Places mono or stereo 8/16-bit PCM WAV files anywhere from hard left (`-1.0`) to hard right (`+1.0`) using exact `cos/sin` constant-power gain law.
- **Multi-Track Stem Mixer (`mix_wav_stems`)**: Combines multiple WAV stems with per-track `gain_db`, `pan`, `mute`, and `offset_ms` into a unified stereo master WAV with optional soft-clip headroom guard.
- **Pan-Law Gain Table (`compute_pan_law_gains`)**: Returns left/right linear gains, dB offsets, and power sums across pan positions for mixing verification.
- **Stereo Balance Meter (`measure_stereo_balance`)**: Computes left/right RMS dBFS, L-R balance delta, and mid/side energy ratio.

## MCP Tools / 工具清单

| Tool | Description (EN / ZH) |
| --- | --- |
| `pan_wav_stereo` | Pan a WAV file across the stereo field using constant-power law / 使用等功率声像律对 WAV 进行左右声像定位 |
| `mix_wav_stems` | Mix multiple WAV stems with gain, pan, mute, and headroom guard / 按增益、声像、静音与余量保护混合多轨 WAV |
| `compute_pan_law_gains` | Compute left/right gain coefficients for a pan position / 计算声像位置的左右声道增益与功率和 |
| `measure_stereo_balance` | Measure L/R RMS dBFS, balance offset, and mid/side energy ratio / 测量立体声左右电平平衡与中侧能量比 |

## CLI Usage / 命令行用法

```bash
python -m src.wav_stereo_pan --list-tools
python -m src.wav_stereo_pan --tool compute_pan_law_gains --args '{"pan":0.0}'
```

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
