# Music Theory & Chord Progression Lab (`music-chord-studio`)

**乐理和弦进行与编曲工坊** — Zero-dependency pure Python 3.12 MCP plugin for chord parsing, scale/mode generation, chord sheet transposition, voice-leading optimization, MIDI event tracks, and ABC notation export.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `parse_chord_symbol` | Parse a chord symbol into root, quality, intervals, notes, MIDI pitches, and Roman numeral. | 解析和弦符号的根音、性质、音程、音名、MIDI 音高及级数功能。 |
| `generate_scale_mode` | Generate notes, diatonic triads/sevenths, and suggested progressions for a scale or mode. | 生成指定调式音阶、顺阶三/七和弦以及推荐和弦进行。 |
| `transpose_progression` | Transpose chord lists or bracket/bar chord sheets by semitones or target key. | 按半音或目标调性转调和弦序列或和弦谱文本。 |
| `score_voice_leading` | Build smooth voicings, score voice-leading motion, detect parallel 5ths/8ths, and output ABC + event track. | 生成平滑声部排列、评估声部连接与平行五八度，并导出事件轨与 ABC 谱。 |

## CLI Usage / 命令行用法

```bash
python -m src.music_chord_studio --list-tools
python -m src.music_chord_studio --tool parse_chord_symbol --args '{"symbol": "F#m7b5/C", "key": "G"}'
python -m src.music_chord_studio --tool generate_scale_mode --args '{"root": "D", "mode": "dorian"}'
python -m src.music_chord_studio --tool transpose_progression --args '{"chords": ["Cmaj7", "Am7", "Dm7", "G7"], "from_key": "C", "to_key": "Eb"}'
python -m src.music_chord_studio --tool score_voice_leading --args '{"chords": ["C", "Am", "F", "G7"], "bpm": 110, "key": "C"}'
```

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
