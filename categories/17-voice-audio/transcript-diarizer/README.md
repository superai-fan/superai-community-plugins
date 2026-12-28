# Meeting Transcript Diarizer & Cleaner / 会议转写分轨与口语精修器

`superai-transcript-diarizer` cleans noisy ASR meeting transcripts, merges fragmented speaker turns, computes talk-ratio and interruption analytics, and extracts timestamped action items using pure Python stdlib.

`superai-transcript-diarizer` 基于纯 Python 标准库实现会议转写文本清洗、同说话人语句合并、发言占比与打断统计以及带时间戳的待办事项提取。

## Tools / 工具列表

1. **`clean_transcript`**: Remove English/Chinese filler words, collapse stutters, apply custom glossary replacements, and merge adjacent turns by the same speaker.
   - 清理中英文口头禅与结巴重复词、执行术语表归一化，并合并间隔较短的同说话人连续发言。
2. **`analyze_speakers`**: Compute per-speaker utterance count, estimated or exact duration, talk ratio, speaking pace (WPM/CPM), turn count, overlaps, and interruption matrix.
   - 计算各说话人发言次数、时长、占比、语速、轮次切换、重叠与打断统计。
3. **`extract_action_items`**: Identify timestamped bilingual action items with owner, deadline hint, and priority.
   - 识别带时间戳的中英文待办事项，并提取负责人、截止时间线索与优先级。
4. **`process_meeting_transcript`**: Run the end-to-end pipeline returning cleaned segments, formatted output (`text`, `markdown`, or `srt`), speaker statistics, and action items.
   - 一键执行完整流水线，输出精修结果（支持 `text`、`markdown`、`srt`）、发言统计与待办清单。

## CLI Usage / 命令行用法

```bash
python -m src.transcript_diarizer --list-tools
python -m src.transcript_diarizer --tool clean_transcript --args '{"transcript": "[00:00:01 - 00:00:05] Alice: Um, I I think we should ship super ai next Friday."}'
python -m src.transcript_diarizer --tool analyze_speakers --args '{"transcript": "[00:00:00 - 00:00:10] Alice: Hello team.\n[00:00:09 - 00:00:16] Bob: Sorry to jump in."}'
python -m src.transcript_diarizer --tool extract_action_items --args '{"transcript": "[00:01:20] Bob: I will send the updated spec by Friday."}'
```

## Testing / 运行测试

```bash
python -m pytest -q
```
