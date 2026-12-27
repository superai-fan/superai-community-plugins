# Podcast Edit Decision List & Cut Planner / 播客粗剪决策表与切片规划器

`superai-audio-trim-plan` compiles frame-accurate Edit Decision Lists (EDL) from keep/remove ranges, automatically ripple-shifts chapter markers and SRT subtitles, and audits timeline integrity using pure Python stdlib.

`superai-audio-trim-plan` 根据保留或剪除区间生成帧级精确的编辑决策表（EDL），自动波纹偏移章节标记与 SRT 字幕，并检测时间轴间隙与重叠。

## Tools / 工具列表

1. **`build_edit_plan`**: Build normalized EDL segments (`source_start_ms`, `source_end_ms`, `dest_start_ms`, `dest_end_ms`, and CMX-style EDL text) from `keep` or `remove` ranges with optional frame snapping.
   - 从保留或剪除区间构建规范化 EDL 片段与 CMX 风格文本清单，支持帧率吸附。
2. **`ripple_shift_chapters`**: Remap chapter markers from source timeline onto the edited output timeline, dropping or annotating chapters removed by cuts.
   - 将章节时间戳波纹映射至粗剪后的新时间轴。
3. **`ripple_shift_subtitles`**: Trim, drop, and ripple-shift SRT subtitle cues to stay synchronized after podcast cuts.
   - 根据剪辑区间自动裁切、剔除并波纹偏移 SRT 字幕。
4. **`audit_edl_timeline`**: Verify EDL source bounds, positive durations, and gapless/non-overlapping destination timeline continuity.
   - 校验 EDL 源区间越界、时长合法性与目标时间轴连续性。

## CLI Usage / 命令行用法

```bash
python -m src.audio_trim_plan --list-tools
python -m src.audio_trim_plan --tool build_edit_plan --args '{"total_duration_sec": 120, "remove_ranges": [{"start_sec": 10, "end_sec": 25, "reason": "retake"}]}'
```

## Testing / 运行测试

```bash
python -m pytest -q
```
