# Teleprompter & Cue-Sheet Timing Studio / 提词器节奏与口播分镜计时工坊

`superai-speech-cue-teleprom` turns speaking scripts with inline markers (`[pause:1s]`, `[slide:2]`, `*emphasis*`) into timed cue sheets, audits pacing and breath lengths, fits scripts to target durations, and exports zero-CDN offline HTML teleprompters.

`superai-speech-cue-teleprom` 将带行内标记（`[pause:1s]`、`[slide:2]`、`*重音*`）的口播稿转换为精确计时的提词分镜表，审计换气长度与语速节奏，拟合目标时长，并导出零外部 CDN 的离线 HTML 提词器。

## Tools / 工具列表

1. **`build_teleprompter_cues`**: Segment scripts into timed teleprompter cues with cumulative start/end timestamps, slide markers, pause durations, and emphasis highlights.
   - 将脚本切分为带起止时间戳、幻灯片切换标记、停顿与重音提示的提词器分镜序列。
2. **`export_teleprompter_html`**: Render a standalone zero-CDN HTML teleprompter with inline CSS/JS (play/pause, scroll speed slider, font scaling, mirror mode, slide badge).
   - 导出零 CDN 离线 HTML 提词器，内置播放/暂停、滚屏速度、字号缩放与镜像翻转控制。
3. **`audit_script_pacing`**: Check breath-length run-on cues, slide dwell time, pause ratio, and overall speaking speed warnings.
   - 检查单句过长换气困难、幻灯片停留过短、停顿比例与整体语速风险。
4. **`fit_script_to_duration`**: Compute the required WPM/CPM speaking pace adjustment (and cut/add word budget) to match a target runtime.
   - 计算适配目标时长所需的语速调整倍率及增删字数预算。

## CLI Usage / 命令行用法

```bash
python -m src.speech_cue_teleprom --list-tools
python -m src.speech_cue_teleprom --tool build_teleprompter_cues --args '{"script": "[slide:1] Welcome *team*! [pause:1s]\nLet us review our Q3 roadmap."}'
python -m src.speech_cue_teleprom --tool fit_script_to_duration --args '{"script": "Hello world [pause:1s] welcome back.", "target_sec": 3.0}'
```

## Testing / 运行测试

```bash
python -m pytest -q
```
