# Timed Lyrics to Styled ASS Subtitle Forge / 歌词时间轴转 ASS 特效字幕工坊

`superai-audio-lrc-to-ass` converts LRC, Enhanced-LRC (emitting karaoke `\k` centisecond tags), and SRT subtitles into styled Advanced SubStation Alpha (`.ass`) scripts with resolution presets, dual-language styles, safe margins, and fade effects using pure Python stdlib.

`superai-audio-lrc-to-ass` 将 LRC、增强型逐字 LRC（输出 `\k` 卡拉 OK 百分秒标签）以及 SRT 字幕转换为带样式的 ASS 特效字幕，内置多种分辨率预设、双语轨道样式、安全边距与淡入淡出。

## Tools / 工具列表

1. **`list_ass_presets`**: List built-in canvas/style presets (`1080p`, `720p`, `vertical_9x16`, `square_1x1`).
   - 列出内置画布分辨率与安全边距预设。
2. **`convert_lrc_to_ass`**: Convert LRC or Enhanced-LRC (with optional secondary translation LRC) into styled ASS with `\k` karaoke tags and `\fad(in,out)`.
   - 将 LRC/增强型逐字 LRC（及可选译文 LRC）转换为带卡拉 OK `\k` 与淡入淡出效果的 ASS 脚本。
3. **`convert_srt_to_ass`**: Convert single- or two-line bilingual SRT subtitles into styled ASS with distinct Primary/Secondary styles.
   - 将单语或双行双语 SRT 转换为带独立主副样式的 ASS 脚本。
4. **`audit_ass_script`**: Validate ASS sections (`[Script Info]`, `[V4+ Styles]`, `[Events]`), timestamp ordering, style references, and dialogue overlaps.
   - 校验 ASS 脚本分区完整性、时间顺序、样式引用有效性及对白重叠。

## CLI Usage / 命令行用法

```bash
python -m src.audio_lrc_to_ass --list-tools
python -m src.audio_lrc_to_ass --tool convert_lrc_to_ass --args '{"lrc_content": "[00:01.00]<00:01.00>Hel<00:01.40>lo <00:01.80>world", "preset": "vertical_9x16"}'
```

## Testing / 运行测试

```bash
python -m pytest -q
```
