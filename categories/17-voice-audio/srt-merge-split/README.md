# Multi-Part Subtitle Splitter & Offset Joiner / 多段字幕按时长拆分与无缝拼接器

`superai-srt-merge-split` splits SRT/VTT subtitle tracks at duration ceilings or chapter markers, joins multi-part reels with cumulative time offsets, and shifts timestamps cleanly using pure Python stdlib.

`superai-srt-merge-split` 基于纯 Python 标准库实现 SRT/VTT 字幕按时长或章节节点拆分、多段分卷字幕累计偏移无缝拼接以及整体时间轴精确平移。

## Tools / 工具列表

1. **`split_subtitles_by_duration`**: Partition an SRT/VTT track into chunks of at most `max_part_sec` with sequential re-indexing and optional timestamp rebasing to `00:00:00`.
   - 按最大分卷时长切分 SRT/VTT 字幕，自动重排编号并支持重置起点。
2. **`split_subtitles_at_markers`**: Split subtitles at explicit timestamp boundaries (`markers_sec`) into chapter-aligned parts.
   - 按指定时间标记点将字幕切分为与章节对齐的多个片段。
3. **`merge_subtitle_parts`**: Concatenate multiple SRT/VTT parts using explicit `duration_sec` offsets or auto-chaining from each part's final cue end time plus optional gap.
   - 将多段字幕按显式时长或自动末句结束时间叠加偏移后无缝拼接。
4. **`shift_subtitle_timestamps`**: Shift every cue in an SRT/VTT file by `offset_ms` (clamping safely at 0).
   - 将整份字幕的所有时间轴精确平移 `offset_ms` 毫秒。

## CLI Usage / 命令行用法

```bash
python -m src.srt_merge_split --list-tools
python -m src.srt_merge_split --tool shift_subtitle_timestamps --args '{"content": "1\n00:00:01,000 --> 00:00:03,000\nHello\n", "offset_ms": 2500}'
```

## Testing / 运行测试

```bash
python -m pytest -q
```
