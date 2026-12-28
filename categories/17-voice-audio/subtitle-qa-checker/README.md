# Subtitle QA Checker / 字幕质量审计与自动修复器

[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](https://github.com/superai-fan)

- **Plugin ID**: `superai-subtitle-qa-checker`
- **Category**: `语音与音频`
- **Execution Mode**: `cloud_mcp`
- **Compatibility**: `superai`, `mcp`, `SuperAI`
- **Homepage**: [https://superai.fan/plugins/subtitle-qa-checker](https://superai.fan/plugins/subtitle-qa-checker)

## Overview / 概述

**Subtitle QA Checker** audits SRT and WebVTT subtitle tracks for broadcast and streaming readiness. It checks CPS (characters per second) reading speed, overlapping or negative timestamps, max line width (CJK-aware) and lines per cue, orphan single-word lines, punctuation hygiene, and empty cues, then calculates a 0–100 QA score and applies safe deterministic fixes.

**字幕质量审计与自动修复器**面向视频发布与本地化字幕质检，纯 Python 3.12 标准库实现，检测每秒字符阅读速度（CPS）、时间轴重叠/倒挂/负数、兼容全角汉字的最大行宽与行数限制、孤立词换行、多余空格与标点规范问题，并给出 0–100 质量评分及可复现的安全自动修复。

## Tools / 工具列表

| Tool Name | Purpose |
|---|---|
| `audit_subtitles` | Audit SRT/WebVTT subtitles for timing, CPS, layout, orphan, and punctuation issues with QA score and grade. |
| `autofix_subtitles` | Apply safe deterministic fixes (whitespace, ellipsis, micro-overlap trim, orphan join, re-index) and compare before/after scores. |
| `compare_qa_reports` | Compare two audit summaries to quantify fixed issues, remaining issues, and score delta. |

## CLI Usage / 命令行用法

```bash
python src/subtitle_qa_checker.py --list-tools
python src/subtitle_qa_checker.py --tool audit_subtitles --args '{"source":"1\n00:00:00,000 --> 00:00:02,000\nHello world."}'
```

## License / 许可证

Released under the MIT License. Maintained by the [SuperAI Open-Source Community](https://github.com/superai-fan) ([https://superai.fan](https://superai.fan)).
