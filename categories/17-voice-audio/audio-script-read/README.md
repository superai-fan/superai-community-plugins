# Multilingual Narration Timing & Budgeter (`audio-script-read`)

多语种配音脚本时长预算与精简助手 — 100% pure Python 3.12 stdlib.

## Features / 功能特性

- **Multilingual Duration Estimator (`estimate_narration_time`)**: Estimates spoken runtime for `en`, `zh`, `ja`, and `es` scripts (plus `auto` language detection), factoring in punctuation pause bonuses and speaking-pace presets (`slow`, `normal`, `brisk`).
- **Section Budget Audit (`budget_script_sections`)**: Evaluates Markdown or structured section arrays against a target runtime, flags overrun sections, and recommends exact word/character trim quotas.
- **Cross-Language Expansion Matrix (`compare_language_runtimes`)**: Projects estimated runtimes for the same concept across EN, ZH, JA, and ES speaking rates.
- **Trim Quota Planner (`suggest_script_trims`)**: Computes proportional cut targets per section to hit a hard runtime ceiling (e.g., 60s ad spot or 3-minute explainer).

## MCP Tools / 工具清单

| Tool | Description (EN / ZH) |
| --- | --- |
| `estimate_narration_time` | Estimate spoken duration and pause overhead for EN/ZH/JA/ES scripts / 估算英中日西配音脚本的朗读与停顿总时长 |
| `budget_script_sections` | Audit sections against a target runtime and flag overruns / 对照目标时长审计各段落预算并标记超时部分 |
| `compare_language_runtimes` | Project runtime differences across EN/ZH/JA/ES pace profiles / 对比多语种播报速率下的预计时长差异 |
| `suggest_script_trims` | Calculate per-section word/character cut targets to meet a cap / 计算各段落按比例精简的字/词数配额 |

## CLI Usage / 命令行用法

```bash
python -m src.audio_script_read --list-tools
python -m src.audio_script_read --tool estimate_narration_time --args '{"text":"Hello everyone and welcome back."}'
```

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
