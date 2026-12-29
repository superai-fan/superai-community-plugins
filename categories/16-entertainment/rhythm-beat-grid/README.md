# Euclidean Rhythm & Drum Pattern Studio (`rhythm-beat-grid`)

**欧几里得节奏与鼓点网格工坊** — Zero-dependency pure Python 3.12 MCP plugin implementing Bjorklund Euclidean rhythms, multi-track polyrhythm step grids, swing/accent timing compilation, and MIDI-event JSON / ABC notation export.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `generate_euclidean_rhythm` | Compute a Bjorklund Euclidean rhythm `E(pulses, steps, rotation)` with inter-onset gaps and syncopation. | 计算 Bjorklund 欧几里得节奏、时值间隔与切分度。 |
| `build_polyrhythm_grid` | Combine multiple Euclidean or custom tracks into a synchronized LCM step grid with ASCII drum tab. | 合成多轨复合节奏步进网格并输出对齐的 ASCII 鼓谱。 |
| `compile_beat_events` | Compile a drum grid with BPM, swing %, and accent velocity into timestamped MIDI events and ABC notation. | 按 BPM、摇摆度与重音曲线编译 MIDI 事件轨与 ABC 打击乐谱。 |
| `list_world_presets` | Return classic world-music Euclidean rhythm presets (tresillo, cinquillo, bossa, rumba, etc.). | 返回经典世界音乐欧几里得节奏预设（Tresillo、Cinquillo、Bossa 等）。 |

## CLI Usage / 命令行用法

```bash
python -m src.rhythm_beat_grid --list-tools
python -m src.rhythm_beat_grid --tool generate_euclidean_rhythm --args '{"pulses": 5, "steps": 8, "rotation": 0}'
python -m src.rhythm_beat_grid --tool compile_beat_events --args '{"bpm": 115, "swing": 0.16, "tracks": [{"name": "kick", "pulses": 4, "steps": 16}, {"name": "hat", "pulses": 7, "steps": 16}]}'
```

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
