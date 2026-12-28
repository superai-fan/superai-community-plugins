# Multi-Turn Persona & Constraint Drift QA / 多轮对话人设与约束遵循漂移审计器

`superai-multi-turn-drift` is a pure-stdlib MCP plugin for tracking turn-by-turn adherence to system constraints (language, length, format, forbidden/required phrases, JSON validity) and detecting persona drift onset across long conversations.

本插件为纯 Python 3.12 标准库实现的多轮对话漂移审计器，逐轮校验语言、长度、格式、禁用/必选词与 JSON 约束，定位约束退化起始轮并对比多会话表现。

## Tools / 工具清单

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `audit_conversation` | Scores every assistant turn against declarative constraints, computes early-vs-late decay slope, and pinpoints the first violation turn. | 对每轮助手回复核验声明式约束，计算前后半程衰减斜率并定位首次违约轮次。 |
| `detect_drift_onset` | Checks a per-turn adherence series for sustained drop below a threshold using a sliding window. | 基于滑动窗口在逐轮遵循分序列上检测持续漂移起始位置。 |
| `compare_conversations` | Compares adherence and drift metrics across multiple model runs on the same multi-turn prompt scenario. | 对比多个模型运行在同一多轮对话场景下的遵循率与漂移幅度。 |
| `build_reminder_injection` | Generates concise system-reminder reinforcement text targeting the most frequently violated constraints. | 针对高频违约约束生成精简的系统提醒加固文本。 |

## CLI Usage / 命令行用法

```bash
python -m src.multi_turn_drift --list-tools
python -m src.multi_turn_drift --tool audit_conversation --args '{"turns":[{"role":"assistant","text":"Concise reply."}],"constraints":[{"id":"max_len","type":"max_chars","value":40}]}'
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
