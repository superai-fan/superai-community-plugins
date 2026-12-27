# Scale Degree, Cadence & Chord Quiz Lab / 和弦进行终止式与音阶调式测验工坊

Pure Python 3.12 standard-library MCP plugin (`superai-chord-ear-quiz`) for music educators, students, and ear-training practice: deterministic multiple-choice quizzes on cadences, chord qualities, inversions (with figured bass), and scale degrees, plus automatic grading and study tips.

纯 Python 3.12 标准库实现的乐理与和声测验 MCP 插件，支持确定性生成终止式、和弦性质、转位与数字低音、音阶音级选择题，并提供自动评分、分项正确率与复习建议。

## Tools / 工具列表

- `generate_quiz`: Generate a seeded multiple-choice quiz across `cadence`, `chord_quality`, `inversion`, and `scale_degree` topics with optional answer-key hiding.
- `grade_quiz`: Score user responses against a seeded quiz, returning percentage, per-item explanations, weak-topic summary, and study advice.
- `identify_cadence`: Classify a chord sequence in a specified key as Authentic (`V–I`), Plagal (`IV–I`), Half (`?–V`), Deceptive (`V–vi`), or `ii–V–I`.
- `identify_chord_inversion`: Determine root position vs 1st/2nd/3rd inversion and figured-bass notation (`5/3`, `6`, `6/4`, `7`, `6/5`, `4/3`, `4/2`) from chord notes or slash notation.

## CLI Usage / 命令行用法

```bash
python -m src.chord_ear_quiz --list-tools
python -m src.chord_ear_quiz --tool generate_quiz --args '{"count": 5, "seed": 42}'
python -m src.chord_ear_quiz --tool identify_cadence --args '{"key": "C", "chords": ["G7", "C"]}'
python -m src.chord_ear_quiz --tool identify_chord_inversion --args '{"chord": "G7", "bass": "B"}'
```

## License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
