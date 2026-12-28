# Speech Disfluency, Pace & Clarity Scorer / 口播赘词语速与表达清晰度评分器

`superai-speech-filler-stat` measures filler-word density, repeated phrases, speaking pace burst variance, sentence complexity, and rehearsal-over-rehearsal clarity gains for English and Chinese scripts using pure Python stdlib.

`superai-speech-filler-stat` 基于纯 Python 标准库分析中英文口播文本的口头禅密度、重复短语、语速爆发波动、句式复杂度，并支持多次排练改进对比。

## Tools / 工具列表

1. **`analyze_disfluencies`**: Count English and Chinese filler words, filler rate per 100 units, per-minute rate (when duration is given), and repeated word/bigram stutters.
   - 统计中英文口头禅分布、每百词/每分钟密度以及重复词/二元短语结巴。
2. **`analyze_pace_variance`**: Evaluate speaking speed (WPM/CPM) across timestamped segments, flagging rush bursts and sluggish sections with standard deviation / coefficient of variation.
   - 计算分段语速均值、标准差与变异系数，识别过快或过慢片段。
3. **`score_speech_clarity`**: Produce a 0–100 clarity scorecard combining filler penalty, stutter penalty, sentence length, and actionable coaching recommendations.
   - 综合赘词、重复、句长与语速输出 0–100 分清晰度评级与改进建议。
4. **`compare_rehearsals`**: Compare two rehearsal transcripts (before vs after) showing exact deltas in filler density, stutters, and clarity score.
   - 对比两次排练转写文本，量化赘词率、重复数与清晰度得分进步幅度。

## CLI Usage / 命令行用法

```bash
python -m src.speech_filler_stat --list-tools
python -m src.speech_filler_stat --tool score_speech_clarity --args '{"transcript": "Um, I think basically we are ready to ship the update today.", "duration_sec": 6.0}'
```

## Testing / 运行测试

```bash
python -m pytest -q
```
