# Ear-Training Interval & Scale Quiz Engine (`music-rhythm-quiz`)

**乐理音程和弦与音阶刷题引擎** — Zero-dependency pure Python 3.12 MCP plugin generating deterministic music-theory quizzes (intervals, chord qualities, scales/modes, key signatures), grading answers with full explanations, and producing adaptive study summaries targeting weak topics.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `generate_music_quiz` | Generate a seeded quiz set across `intervals`, `chords`, `modes`, and `key_signatures`. | 生成覆盖音程、和弦、调式与调号的可复现乐理测验题组。 |
| `grade_quiz_answers` | Grade submitted answers, return explanations, and break down accuracy by topic. | 核验作答并返回详尽乐理解析与各主题正确率。 |
| `build_study_plan` | Analyze historical attempts to rank weak topics and recommend targeted drill ratios. | 基于历史错题统计生成自适应弱项训练配比与学习计划。 |
| `lookup_interval_info` | Look up interval name, semitone distance, consonance class, and reference song cue. | 查询音程名称、半音数、协和度分类与记忆参考。 |

## CLI Usage / 命令行用法

```bash
python -m src.music_rhythm_quiz --list-tools
python -m src.music_rhythm_quiz --tool generate_music_quiz --args '{"count": 4, "seed": 42, "topics": ["intervals", "chords"]}'
python -m src.music_rhythm_quiz --tool lookup_interval_info --args '{"semitones": 7}'
```

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
