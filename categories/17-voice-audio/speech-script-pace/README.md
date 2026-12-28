# Speech Script Pace / 口播脚本语速与提词分析器

[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](https://github.com/superai-fan)

- **Plugin ID**: `superai-speech-script-pace`
- **Category**: `语音与音频`
- **Execution Mode**: `cloud_mcp`
- **Compatibility**: `superai`, `mcp`, `SuperAI`
- **Homepage**: [https://superai.fan/plugins/speech-script-pace](https://superai.fan/plugins/speech-script-pace)

## Overview / 概述

**Speech Script Pace** helps voice-over artists, podcasters, and presenters prepare natural-sounding scripts. Built in pure Python 3.12 stdlib, it calculates mixed English/Chinese speaking durations, injects breath and pause markers, lints tongue-twisters and unexpanded numbers/symbols, and chunks scripts into timed teleprompter cards.

**口播脚本语速与提词分析器**面向配音员、播客主播与演讲者，纯 Python 3.12 标准库实现，支持中英混排 WPM/CPM 时长预估、气口与停顿标记自动插入、数字/货币/百分比读法展开提示、长难句与绕口令检测以及带时间戳的提词器分卡。

## Tools / 工具列表

| Tool Name | Purpose |
|---|---|
| `estimate_pacing` | Estimate bilingual speaking duration with punctuation pauses and target-duration fit checks. |
| `inject_breath_markers` | Insert `[breath]` and `[pause]` cues at natural clause boundaries. |
| `lint_script` | Flag unexpanded numbers, currencies, percentages, abbreviations, long sentences, and tongue-twisters. |
| `chunk_teleprompter` | Split a script into visual teleprompter cards with per-card start/end timing. |

## CLI Usage / 命令行用法

```bash
python src/speech_script_pace.py --list-tools
python src/speech_script_pace.py --tool estimate_pacing --args '{"script":"Hello world, welcome to the show.","target_seconds":10}'
```

## License / 许可证

Released under the MIT License. Maintained by the [SuperAI Open-Source Community](https://github.com/superai-fan) ([https://superai.fan](https://superai.fan)).
