# Narration Script Breath, Pause & Stress Map / 口播气口停顿与重音节奏标注器

`superai-voice-breath-guide` marks ergonomic breath/pause spots (`/` catch breath, `//` full reset) inside voiceover scripts, detects tongue-twister consonant clusters, checks vocal stamina spans, and generates stress emphasis hints using pure Python stdlib.

`superai-voice-breath-guide` 基于纯 Python 标准库为口播脚本标注自然气口与换气点（`/` 短换气、`//` 完整停顿），检测绕口令音簇、审计连续高负荷长句并生成重音提示。

## Tools / 工具列表

1. **`annotate_breath_marks`**: Insert `/` (short catch breath) and `//` (full reset pause) markers based on punctuation, clause length, and target speaking pace.
   - 按标点、从句长度与目标语速自动插入 `/` 短换气与 `//` 完整停顿标记。
2. **`detect_tongue_twisters`**: Flag rapid alliteration, repeated sibilants (`s/sh/z/ch`), consonant clusters, and tricky CJK character repetitions likely to trip narration.
   - 识别易嘴瓢的英文头韵/擦音密集段与中文高频重复字词。
3. **`audit_vocal_stamina`**: Identify marathon clauses exceeding comfortable single-breath duration (`max_single_breath_sec`) and dense multi-sentence runs lacking reset pauses.
   - 检查超出单口气舒适时长与缺乏重置停顿的连续长段。
4. **`build_narration_guide`**: Compile an annotated Markdown rehearsal guide combining breath marks, stress cues (`**word**`), tongue-twister alerts, and stamina score.
   - 输出整合气口、重音、绕口令预警与体能评分的 Markdown 排练指导稿。

## CLI Usage / 命令行用法

```bash
python -m src.voice_breath_guide --list-tools
python -m src.voice_breath_guide --tool annotate_breath_marks --args '{"script": "When recording narration, pacing matters for every single listener. Take a breath here!"}'
```

## Testing / 运行测试

```bash
python -m pytest -q
```
