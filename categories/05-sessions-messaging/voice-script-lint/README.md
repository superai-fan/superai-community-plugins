# Voice Script Lint / 口播脚本节奏与清晰度审计

Pure Python 3.12 stdlib spoken-script auditor for podcasts, explainer videos, and webinars. Estimates bilingual EN/ZH speaking duration, flags breath-taxing long sentences, measures jargon/filler density, and checks visual-callout cue cadence.

纯 Python 3.12 标准库实现的播客、视频与直播口播脚本体检插件。估算中英文口播时长、识别过长无停顿气口句、统计专业术语与口头禅密度，并评估画面提示切换节奏。

## Features / 功能特性

- **Duration & Pacing Estimator / 语速与时长估算**: Calculates runtime from Latin WPM and CJK chars/min while discounting stage directions (`[SLIDE]`, `[PAUSE]`).
- **Breath-Sentence Audit / 气口长句检测**: Flags sentences exceeding comfortable spoken breath length and suggests natural split cues.
- **Jargon & Filler Density / 术语与口头禅检测**: Measures acronym/jargon density and spoken filler phrases (`basically`, `actually`, `其实`, `那个`).
- **Visual-Callout Cadence / 视觉提示节奏**: Evaluates interval between `[SLIDE]`, `[DEMO]`, `[CHART]`, `[B-ROLL]` markers to prevent static visual fatigue.
- **Readiness Report / 综合报告**: Outputs Markdown tables or JSON diagnostics.

## Tools / 工具列表

| Tool | Description / 说明 |
| --- | --- |
| `estimate_script_duration` | Estimate bilingual spoken duration excluding cues / 估算双语脚本朗读时长 |
| `flag_long_breath_sentences` | Detect sentences too long for a single breath / 识别过长无停顿气口长句 |
| `audit_jargon_and_fillers` | Measure acronym/jargon load and filler words / 统计术语与口头禅密度 |
| `check_visual_callout_cadence` | Check spacing between visual/slide cues / 检查画面与幻灯片切换节奏 |
| `render_script_lint_report` | Output Markdown or JSON spoken-script audit / 输出 Markdown 或 JSON 审计报告 |

## CLI Usage / 命令行用法

```bash
python -m src.voice_script_lint --list-tools
python -m src.voice_script_lint --tool estimate_script_duration --args '{"script":"[SLIDE 1] Welcome to our quarterly engineering briefing."}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

out = handle_tool(
    "estimate_script_duration",
    {"script": "[SLIDE] Today we review latency wins across three regions.", "words_per_min": 140},
)
print(out["result"]["duration_sec"], out["result"]["word_count"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
