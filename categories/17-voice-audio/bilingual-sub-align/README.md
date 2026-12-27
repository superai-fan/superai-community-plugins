# Bilingual Subtitle Aligner & Timing Sync / 双语字幕时间轴对齐与校时器

`superai-bilingual-sub-align` aligns dual-language SRT/VTT subtitle tracks via dynamic programming, corrects linear timing drift (`a*t + b`), exports merged SRT/VTT/ASS files, and audits overlap/gap/readability issues.

`superai-bilingual-sub-align` 基于动态规划实现双语 SRT/VTT 字幕时间轴对齐，支持线性漂移校时（`a*t + b`）、双轨 SRT/VTT/ASS 导出以及重叠、间隙与可读性审计。

## Tools / 工具列表

1. **`align_subtitles`**: Run dynamic-programming alignment between primary and secondary SRT/VTT tracks supporting 1-1, 1-2, and 2-1 cue matches.
   - 使用动态规划对齐主副字幕轨道，支持 1-1、1-2、2-1 合并匹配。
2. **`rescale_subtitles`**: Apply linear drift correction (`t' = a * t + b`) from explicit `scale`/`offset_ms` or auto-fit via 2+ anchor points.
   - 执行线性时间漂移校时（`t' = a * t + b`），支持显式参数或锚点最小二乘拟合。
3. **`merge_bilingual_subtitles`**: Align and export dual-track cues into `srt`, `vtt`, or `ass` format with configurable ordering.
   - 对齐并合并输出双语 `srt`、`vtt` 或 `ass` 字幕文件，支持上下轨顺序配置。
4. **`audit_subtitles`**: Audit SRT/VTT subtitles for overlaps, narrow gaps, inverted/abnormal durations, excessive CPS, and line limits.
   - 审计字幕时间轴重叠、过窄间隙、异常时长、阅读速度（CPS）过高及行数超限问题。

## CLI Usage / 命令行用法

```bash
python -m src.bilingual_sub_align --list-tools
python -m src.bilingual_sub_align --tool audit_subtitles --args '{"content": "1\n00:00:01,000 --> 00:00:03,000\nHello world\n"}'
python -m src.bilingual_sub_align --tool rescale_subtitles --args '{"content": "1\n00:00:01,000 --> 00:00:03,000\nHello\n", "scale": 1.001, "offset_ms": 250}'
```

## Testing / 运行测试

```bash
python -m pytest -q
```
