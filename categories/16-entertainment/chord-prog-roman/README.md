# Melody-to-Chord & Roman-Numeral Analyzer / 旋律配和弦与罗马数字和声分析器

Pure Python 3.12 standard-library MCP plugin (`superai-chord-prog-roman`) for Roman-numeral harmonic analysis, key auto-detection, cadence/modulation detection, dynamic-programming melody harmonization, and jazz/pop reharmonization suggestions.

纯 Python 3.12 标准库实现的乐理与和声分析 MCP 插件，支持罗马数字标记解析、大小调自动识别、终止式与转调检测、动态规划旋律配和弦以及副属/三全音/借用和弦重配建议。

## Tools / 工具列表

- `analyze_progression`: Parse chords in an explicit or auto-detected key into Roman numerals (`ii`, `V7`, `I`, `V/V`, `bVII`), harmonic functions, pitch classes, and diatonic fit score.
- `detect_cadences_and_modulations`: Detect Authentic (`V-I`), Plagal (`IV-I`), Half (`?-V`), Deceptive (`V-vi`), `ii-V-I`, Andalusian, Circle-of-Fifths chains, and sliding-window key changes.
- `harmonize_melody`: Use dynamic programming over diatonic triads or seventh chords to harmonize melody notes per measure/beat with top alternative chords.
- `suggest_reharmonization`: Generate tritone substitutions, relative major/minor swaps, secondary dominants, modal-interchange borrowings, and seventh extensions with rationale.

## CLI Usage / 命令行用法

```bash
python -m src.chord_prog_roman --list-tools
python -m src.chord_prog_roman --tool analyze_progression --args '{"chords": ["Dm7", "G7", "Cmaj7"], "key": "C"}'
python -m src.chord_prog_roman --tool detect_cadences_and_modulations --args '{"chords": ["Cmaj7", "Am7", "Dm7", "G7", "Cmaj7"], "key": "C"}'
python -m src.chord_prog_roman --tool harmonize_melody --args '{"notes": ["E4", "D4", "C4", "D4"], "key": "C"}'
python -m src.chord_prog_roman --tool suggest_reharmonization --args '{"chords": ["C", "Am", "F", "G7", "C"], "key": "C"}'
```

## License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
