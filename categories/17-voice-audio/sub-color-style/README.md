# Accessible Subtitle Styling & Contrast QA / 字幕配色描边与背景盒无障碍审计器

`superai-sub-color-style` tests subtitle foreground, outline, and semi-transparent background box colors against light, midtone, and dark video frames using WCAG 2.1 contrast ratios, and generates compliant WebVTT `::cue` CSS and ASS `Style:` lines using pure Python stdlib.

`superai-sub-color-style` 基于 WCAG 2.1 对比度算法评估字幕文字、描边与半透明背景盒在亮色、中间调与暗色画面上的可读性，并输出规范的 WebVTT `::cue` CSS 与 ASS `Style:` 配置。

## Tools / 工具列表

1. **`audit_subtitle_contrast`**: Alpha-composite the subtitle box over dark/mid/light reference frames, compute text/box and text/outline WCAG contrast ratios, and flag AA/AAA failures.
   - 计算半透明背景盒叠加在明/中/暗参考画面后的真实对比度，评估 AA/AAA 合规性。
2. **`recommend_accessible_style`**: Return WCAG-passing subtitle style presets (`netflix_box`, `high_contrast_yellow`, `clean_outlined`, `soft_cinema`).
   - 按目标场景推荐满足 AA/AAA 的字幕配色预设。
3. **`export_vtt_cue_css`**: Emit clean WebVTT `::cue` CSS rules with text color, translucent background, padding, and shadow fallback.
   - 导出可直接使用的 WebVTT `::cue` CSS 样式。
4. **`export_ass_style_line`**: Convert hex colors and alpha opacity into ASS BGR `&HAABBGGRR` format and emit a valid `[V4+ Styles]` `Style:` line.
   - 将十六进制色值与透明度换算为 ASS `&HAABBGGRR` 格式并生成 `Style:` 行。

## CLI Usage / 命令行用法

```bash
python -m src.sub_color_style --list-tools
python -m src.sub_color_style --tool audit_subtitle_contrast --args '{"text_color": "#FFFFFF", "bg_color": "#000000", "bg_opacity": 0.75}'
```

## Testing / 运行测试

```bash
python -m pytest -q
```
