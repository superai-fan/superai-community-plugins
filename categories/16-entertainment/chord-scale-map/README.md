# Scale-to-Chord Compatibility & Mode Finder / 音阶和弦匹配与调式即兴查找工坊

Pure Python 3.12 standard-library MCP plugin (`superai-chord-scale-map`) for chord-scale theory, mode generation, avoid-note detection, tension labeling, and shared-scale lookup for improvisation over chord changes.

纯 Python 3.12 标准库实现的音阶—和弦匹配与调式即兴工具 MCP 插件，支持查询任意和弦兼容的教会调式、旋律/和声小调派生音阶、五声与减/全音阶，分析避用音与张力音，并为和弦进行寻找共同音阶。

## Tools / 工具列表

- `match_scales_for_chord`: Rank compatible scales/modes for any chord symbol, listing chord tones, color tensions, and classic jazz avoid notes.
- `build_scale`: Construct a scale from root and scale name returning note names, intervals, degree labels, and built diatonic triads/seventh chords.
- `find_shared_scales`: Discover single parent scales (e.g. `C ionian`, `A aeolian`) that fit every chord in a progression for modal soloing.
- `analyze_avoid_notes`: Classify candidate melody notes over a chord into `chord_tone`, `available_tension`, `avoid_note`, or `outside_chromatic`.

## CLI Usage / 命令行用法

```bash
python -m src.chord_scale_map --list-tools
python -m src.chord_scale_map --tool match_scales_for_chord --args '{"chord": "Dm7"}'
python -m src.chord_scale_map --tool build_scale --args '{"root": "D", "scale": "dorian"}'
python -m src.chord_scale_map --tool find_shared_scales --args '{"chords": ["Dm7", "G7", "Cmaj7"]}'
python -m src.chord_scale_map --tool analyze_avoid_notes --args '{"chord": "Cmaj7", "notes": ["C", "D", "E", "F", "G", "A", "B"]}'
```

## License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
