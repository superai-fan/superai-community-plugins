# Pure-Python WAV Crossfade & Multi-Join (`wav-fade-splice`)

纯 Python WAV 无缝交叉淡化拼接器 — 100% pure Python 3.12 stdlib using `wave`, `struct`, and `math`.

## Features / 功能特性

- **Multi-Clip Crossfade Splicing (`splice_wav_clips`)**: Joins two or more PCM WAV clips with configurable `linear` or `equal_power` sine/cosine crossfades (or optional silence gap insertion), returning output duration and per-clip timeline offsets.
- **Format Compatibility Audit (`check_clip_compatibility`)**: Verifies sample rate, channel count, and bit depth parity across WAV clips before splicing.
- **Dry-Run Splice Timeline (`plan_splice_timeline`)**: Computes exact cumulative start/end timestamps, chapter markers, and overlap durations without writing output audio.
- **Equal-Power Curve Preview (`generate_crossfade_curve`)**: Outputs normalized fade-out/fade-in gain coefficients for DSP inspection.

## MCP Tools / 工具清单

| Tool | Description (EN / ZH) |
| --- | --- |
| `splice_wav_clips` | Join multiple PCM WAV files with linear/equal-power crossfade or gap / 使用线性/等功率交叉淡化或静音间隔拼接多个 WAV |
| `check_clip_compatibility` | Audit WAV clips for matching sample rate, channels, and bit depth / 检查待拼接 WAV 的采样率、声道与位深一致性 |
| `plan_splice_timeline` | Calculate exact spliced timeline offsets and chapter markers / 预演拼接后时间轴与章节起止点 |
| `generate_crossfade_curve` | Emit normalized fade-out and fade-in gain curves / 生成线性或等功率淡出/淡入增益曲线表 |

## CLI Usage / 命令行用法

```bash
python -m src.wav_fade_splice --list-tools
python -m src.wav_fade_splice --tool generate_crossfade_curve --args '{"curve":"equal_power","steps":5}'
```

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
