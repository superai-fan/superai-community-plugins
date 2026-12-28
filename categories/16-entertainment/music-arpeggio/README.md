# Chord Arpeggio Pattern & Voicing Lab / 和弦琶音织体与声部排列编曲工坊

Pure Python 3.12 standard-library MCP plugin (`superai-music-arpeggio`) for expanding chords and progressions into musical arpeggio textures (`up`, `down`, `up_down`, `alberti`, `waltz`, `broken_3`, `skip_up`) with minimal voice-leading inversion selection, MIDI event timing, and ABC notation export.

纯 Python 3.12 标准库实现的和弦琶音与声部排列编曲 MCP 插件，支持多种经典琶音织体（上行、下行、往返、阿尔贝蒂低音、圆舞曲等）、自动最小半音位移转位连接、MIDI 时序事件与 ABC 记谱导出。

## Tools / 工具列表

- `list_patterns`: List all supported arpeggio patterns with step indices and stylistic notes.
- `expand_chord_arpeggio`: Generate note names, MIDI numbers, start ms, and durations for a single chord across chosen pattern, octave, inversion, and BPM.
- `voice_lead_progression`: Select optimal inversions for a chord progression minimizing total semitone voice-leading distance between consecutive chords.
- `export_progression_abc`: Expand an entire voice-led chord progression into timed note events and valid ABC notation (`X:1`, `M:4/4`, `L:1/8`).

## CLI Usage / 命令行用法

```bash
python -m src.music_arpeggio --list-tools
python -m src.music_arpeggio --tool expand_chord_arpeggio --args '{"chord": "Cmaj7", "pattern": "up_down", "bpm": 120}'
python -m src.music_arpeggio --tool voice_lead_progression --args '{"chords": ["C", "Am", "F", "G7", "C"]}'
python -m src.music_arpeggio --tool export_progression_abc --args '{"chords": ["C", "G", "Am", "F"], "pattern": "alberti"}'
```

## License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
