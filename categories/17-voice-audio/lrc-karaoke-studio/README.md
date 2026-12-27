# LRC Lyrics Sync & Karaoke Studio / LRC 歌词时间轴与卡拉 OK 工坊

`superai-lrc-karaoke-studio` parses standard and Enhanced-LRC (`<mm:ss.xx>`) karaoke lyrics, rescales timestamps, audits syllable ordering, merges bilingual tracks, and exports SRT/VTT subtitles using pure Python stdlib.

`superai-lrc-karaoke-studio` 基于纯 Python 标准库解析标准与增强型 LRC（`<mm:ss.xx>`）歌词，支持时间平移与倍速校时、逐字标签质检、双语歌词合并与 SRT/VTT 字幕导出。

## Tools / 工具列表

1. **`lint_lrc`**: Parse LRC/Enhanced-LRC metadata and lines, auditing out-of-order line timestamps, duplicate cues, out-of-order or overflowing syllable tags, and empty lyric lines.
   - 解析 LRC 与增强型逐字歌词，检测行时间戳乱序、重复、逐字标签倒挂或越界等问题。
2. **`rescale_lrc`**: Shift and/or speed-scale all line and Enhanced-LRC syllable timestamps (`t' = speed * t + offset_ms`), respecting `[offset:]` metadata when enabled.
   - 平移或变速缩放所有行级与逐字级时间戳（`t' = speed * t + offset_ms`）。
3. **`merge_bilingual_lrc`**: Merge primary and translation LRC files by timestamp tolerance into dual-line LRC output.
   - 按时间戳容差合并主歌词与译文歌词，输出双语 LRC。
4. **`export_lrc_subtitles`**: Convert LRC or Enhanced-LRC lyrics into clean `srt`, `vtt`, or `lrc` format (with optional syllable tags preserved).
   - 将 LRC/增强型 LRC 转换为 `srt`、`vtt` 或规范化 `lrc` 文件。

## CLI Usage / 命令行用法

```bash
python -m src.lrc_karaoke_studio --list-tools
python -m src.lrc_karaoke_studio --tool lint_lrc --args '{"content": "[ti:Demo]\n[00:01.00]<00:01.00>Hel<00:01.40>lo <00:01.80>world"}'
python -m src.lrc_karaoke_studio --tool export_lrc_subtitles --args '{"content": "[00:01.00]Hello\n[00:04.00]World", "output_format": "srt"}'
```

## Testing / 运行测试

```bash
python -m pytest -q
```
