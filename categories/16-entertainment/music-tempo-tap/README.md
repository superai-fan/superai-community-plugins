# BPM, Delay-Time & Polyrhythm Calculator / 节拍 BPM 延迟毫秒与复节奏计算工坊

Pure Python 3.12 standard-library MCP plugin (`superai-music-tempo-tap`) for audio producers, rhythm-game designers, and musicians: exact BPM-to-ms/Hz delay & LFO tables, tap-tempo stability analysis, polyrhythm LCM step grids, and metric modulation/time-stretch calculations.

纯 Python 3.12 标准库实现的音乐制作与节奏计算 MCP 插件，提供 BPM 到毫秒/赫兹延迟与 LFO 参数表、打拍测速与稳定性分析、复节奏（如 3:2 / 4:3）最小公倍数网格以及速度调制/拉伸比换算。

## Tools / 工具列表

- `tempo_delay_table`: Compute straight, dotted, and triplet note lengths in ms and LFO frequencies (Hz) for `1/1`–`1/64`, plus reverb pre-delay and bar length suggestions.
- `analyze_tap_tempo`: Derive mean and median BPM, outlier-trimmed interval stats, jitter CV, stability rating, and classical tempo marking from tap timestamps.
- `build_polyrhythm_grid`: Build an `a:b` polyrhythm grid over `lcm(a, b)` steps with ASCII display, hit timestamps in ms, and accent coincidence positions.
- `tempo_ratio_calc`: Calculate half-time, double-time, dotted-eighth/triplet metric modulations, time-stretch factor, and linked pitch-shift semitones between two BPMs.

## CLI Usage / 命令行用法

```bash
python -m src.music_tempo_tap --list-tools
python -m src.music_tempo_tap --tool tempo_delay_table --args '{"bpm": 120}'
python -m src.music_tempo_tap --tool analyze_tap_tempo --args '{"timestamps": [0.0, 0.5, 1.0, 1.5, 2.0]}'
python -m src.music_tempo_tap --tool build_polyrhythm_grid --args '{"pulse_a": 3, "pulse_b": 2, "bpm": 120}'
python -m src.music_tempo_tap --tool tempo_ratio_calc --args '{"src_bpm": 120, "dst_bpm": 90}'
```

## License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
