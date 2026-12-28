# Multi-Language Subtitle Sync & Gap Auditor / 多语种字幕同步偏移与缺口审计器

`superai-subtitle-sync-qa` audits multi-language SRT/VTT subtitle tracks against a reference track to detect timestamp drift, missing/extra cues, orphan micro-flashes, and duration-ratio anomalies using pure Python stdlib.

`superai-subtitle-sync-qa` 对照参考语种审计多语种 SRT/VTT 字幕包，检测时间轴漂移、缺失或多余条目、超短闪帧与时长比例异常。

## Tools / 工具列表

1. **`compare_track_sync`**: Match a localized subtitle track against a reference track reporting median/max offset, missing/extra cues, overlaps, and duration-ratio anomalies.
   - 将目标语种字幕与参考轨配对，报告中位/最大偏移、漏译/多余条目与时长异常。
2. **`audit_multilang_pack`**: Audit an entire dictionary of `{lang: srt_or_vtt}` tracks against a chosen `reference_lang`, returning per-language health scores and overall pass/fail status.
   - 对整套多语种字幕包批量审计并输出各语种健康分与汇总结论。
3. **`detect_orphan_flashes`**: Find ultra-short subtitle flashes (`< min_flash_ms`) and tiny inter-cue flicker gaps (`< min_gap_ms`).
   - 检测超短闪帧字幕与过窄闪烁间隙。
4. **`estimate_track_drift`**: Fit linear drift (`t_target = slope * t_ref + intercept_ms`) between paired cues to distinguish constant offset from framerate/speed drift.
   - 对配对字幕拟合线性漂移模型，区分固定偏移与帧率/倍速漂移。

## CLI Usage / 命令行用法

```bash
python -m src.subtitle_sync_qa --list-tools
python -m src.subtitle_sync_qa --tool detect_orphan_flashes --args '{"content": "1\n00:00:01,000 --> 00:00:01,250\nFlash\n"}'
```

## Testing / 运行测试

```bash
python -m pytest -q
```
