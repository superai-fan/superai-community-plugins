# Word-Timestamp JSON to SRT/VTT Compiler / 词级时间戳转精排 SRT/VTT 字幕编译器

`superai-speech-srt-split` groups word-level ASR timestamp JSON lists into clean, punctuation-aware SRT and WebVTT subtitles with balanced two-line breaks, pause splitting, and readability checks using pure Python stdlib.

`superai-speech-srt-split` 基于纯 Python 标准库将 ASR 词级时间戳数组按标点、停顿与行数限制编排为均衡清晰的 SRT 与 WebVTT 字幕。

## Tools / 工具列表

1. **`words_to_srt`**: Convert word timestamps (`word`, `start`, `end` or `start_ms`, `end_ms`) into formatted SubRip (`.srt`) subtitles with readability metrics.
   - 将词级时间戳转换为精排 SRT 字幕并输出可读性指标。
2. **`words_to_vtt`**: Convert word timestamps into WebVTT (`.vtt`) subtitles with optional speaker labels.
   - 将词级时间戳转换为 WebVTT 字幕，支持可选说话人标签。
3. **`validate_word_timestamps`**: Audit word timestamp lists for inverted durations, negative times, overlaps, missing text, and large speech gaps.
   - 校验词级时间戳的倒挂、负值、重叠、空词与长静音缺口。
4. **`optimize_cue_breaks`**: Return structured cue objects (without serialization) for downstream timing or review pipelines.
   - 返回结构化字幕分句结果供下游对齐或审校流程使用。

## CLI Usage / 命令行用法

```bash
python -m src.speech_srt_split --list-tools
python -m src.speech_srt_split --tool words_to_srt --args '{"words": [{"word": "Hello", "start": 0.0, "end": 0.4}, {"word": "world.", "start": 0.45, "end": 0.9}]}'
```

## Testing / 运行测试

```bash
python -m pytest -q
```
