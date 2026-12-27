# Transcript Viral-Clip & Quote Extractor / 播客金句高光片段与短视频切片提取器

`superai-podcast-clip-pick` scores timestamped podcast transcript windows (30–90s) for self-contained hooks, punchy insights, and clean sentence boundaries, exporting ready-to-edit clip EDLs and rebased SRT/VTT captions using pure Python stdlib.

`superai-podcast-clip-pick` 基于纯 Python 标准库对播客转写窗口（30–90 秒）按开场钩子、金句密度与完整性打分，自动推荐短视频切片并导出切片 EDL 与归零 SRT/VTT 字幕。

## Tools / 工具列表

1. **`pick_highlight_clips`**: Select top non-overlapping highlight clips within `[min_clip_sec, max_clip_sec]` with hook preview, score breakdown, and suggested title.
   - 筛选不重叠的高分高光切片，返回开场钩子、评分明细与推荐标题。
2. **`score_clip_window`**: Evaluate a specific transcript window for hook strength, numeric/insight density, sentence closure, and pacing.
   - 对指定时间窗口评估钩子强度、数据/洞察密度、收束完整度与语速。
3. **`export_clip_edl`**: Export picked clips into a compact Markdown + CMX-like EDL cut plan for video/audio editors.
   - 将选中切片导出为 Markdown 剪辑单与简易 EDL 时间表。
4. **`generate_clip_captions`**: Generate zero-rebased SRT or WebVTT caption files for a chosen highlight clip range.
   - 为指定高光切片区间生成时间轴归零的 SRT 或 WebVTT 字幕。

## CLI Usage / 命令行用法

```bash
python -m src.podcast_clip_pick --list-tools
python -m src.podcast_clip_pick --tool pick_highlight_clips --args '{"transcript": "[00:00 - 00:18] Host: Why do 80% of podcasts fail?\n[00:18 - 00:42] Guest: The secret is consistent loudness and clear pacing!", "min_clip_sec": 20, "max_clip_sec": 60, "top_k": 1}'
```

## Testing / 运行测试

```bash
python -m pytest -q
```
