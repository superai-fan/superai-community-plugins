# Pure-Python WAV Delay, Echo & Comb FX (`wav-echo-reverb`)

纯 Python WAV 延迟回声与梳状混响器 — 100% pure Python 3.12 stdlib using `wave`, `struct`, and `math`.

## Features / 功能特性

- **Feedback / Feed-Forward Delay (`apply_delay_echo_wav`)**: Processes 8-bit or 16-bit PCM WAV files through configurable delay time, feedback ratio, optional tail extension, wet/dry mix, and soft-clip headroom guard.
- **Tempo-Synced Delay Calculator (`compute_tempo_delay_ms`)**: Converts BPM and note subdivisions (`1/4`, `1/8`, `1/8d`, `1/16`, `1/4t`, etc.) into exact millisecond delay times and echo-tail decay estimates.
- **Comb-Filter Reverb (`apply_comb_reverb_wav`)**: Multi-tap parallel feedback comb filter bank with gentle low-pass damping for lightweight room/hall ambience.
- **Slapback Presets (`list_delay_presets`)**: Ready-to-use voice slapback, quarter-note echo, small room, and subtle studio ambience parameter sets.

## MCP Tools / 工具清单

| Tool | Description (EN / ZH) |
| --- | --- |
| `apply_delay_echo_wav` | Apply feed-forward or feedback delay/echo to a WAV file / 对 WAV 文件施加前馈或反馈延迟回声 |
| `apply_comb_reverb_wav` | Apply parallel damped comb-filter reverb to a WAV file / 对 WAV 文件施加阻尼梳状混响效果 |
| `compute_tempo_delay_ms` | Compute BPM-synced delay times and RT60 decay estimates / 计算 BPM 节拍同步延迟毫秒数与衰减时间 |
| `list_delay_presets` | Return built-in delay and comb-reverb presets / 获取内置延迟与混响预设参数 |

## CLI Usage / 命令行用法

```bash
python -m src.wav_echo_reverb --list-tools
python -m src.wav_echo_reverb --tool compute_tempo_delay_ms --args '{"bpm":120}'
```

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
