# Podcast Mid-Roll & Natural Pause Marker / 播客中插点与自然停顿定位器

`superai-podcast-ad-marker` scores natural break points in timestamped podcast transcripts and optional silence intervals to recommend pre-roll, mid-roll, and post-roll ad insertion cues without interrupting sentences.

`superai-podcast-ad-marker` 综合分析播客转写时间戳、句末完整性、静音间隔与话题切换幅度，为片头/中插/片尾广告推荐不打断语句的自然停顿插入点。

## Tools / 工具列表

1. **`find_ad_markers`**: Recommend pre-roll, mid-roll, and post-roll markers respecting safe edge buffers, minimum ad spacing, and maximum mid-roll count.
   - 推荐合规的片头、中插与片尾广告位标记，遵守首尾保护区间与最小间隔。
2. **`score_candidate_breaks`**: Score every utterance boundary across sentence finality, silence pause duration, speaker turn change, and lexical topic shift.
   - 对所有语句边界按句末完整性、静音停顿、说话人切换与话题漂移综合打分。
3. **`audit_ad_placement`**: Audit manually placed ad cue timestamps against transcript breaks to flag mid-sentence cuts, edge violations, or overly tight spacing.
   - 审计手工设置的广告位时间戳，标记句中硬切、首尾越界与间隔过密问题。
4. **`export_ad_cue_sheet`**: Render recommended markers into a concise Markdown cue sheet for podcast hosting/DAI platforms.
   - 输出适用于播客托管或动态插播平台的 Markdown 广告位执行单。

## CLI Usage / 命令行用法

```bash
python -m src.podcast_ad_marker --list-tools
python -m src.podcast_ad_marker --tool find_ad_markers --args '{"transcript": "[00:00 - 00:45] Host: Intro.\n[03:00 - 04:00] Host: Topic one.\n[04:03 - 05:00] Guest: Topic two.", "target_midrolls": 1, "edge_buffer_sec": 30, "min_spacing_sec": 60}'
```

## Testing / 运行测试

```bash
python -m pytest -q
```
