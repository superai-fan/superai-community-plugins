# Creator Topic & Calendar Skill / 自媒体选题与排期技能包

**ID:** `superai-creator-topic-skill`  
**Category:** 技能包  
**Execution Mode:** `skill_md`  
**Compat:** `superai`, `mcp`, `skill_md`, `dsh`  
**License:** MIT

## Overview / 简介

Creator Topic & Calendar Skill combines an Agent Skill playbook (`SKILL.md`) with a pure-Python 3.12 stdlib engine for topic matrix generation, hook/headline scoring, weekly content calendar planning, and cross-platform format adaptation.

自媒体选题与排期技能包结合 `SKILL.md` 智能体指令与纯 Python 3.12 标准库实现，提供选题矩阵生成、钩子与标题评分、周度内容排期与跨平台格式适配功能。

## Features / 核心特性

- **Topic Matrix Generator / 选题矩阵**: Crosses content pillars with 6 editorial angles in English or Chinese.
- **Headline Scorer / 标题与钩子评分**: Scores length fit, numeric specificity, curiosity signal, audience clarity, and clickbait hygiene (0–100).
- **Weekly Calendar Builder / 周度排期表**: Generates balanced multi-day publishing schedules across platforms and formats.
- **Cross-Platform Adapter / 跨平台适配**: Adapts drafts to `xiaohongshu`, `zhihu`, `douyin`, `wechat`, `bilibili`, `youtube`, `x`, and `linkedin`.

## Tool Specs / 工具接口 (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `generate_topic_matrix` | Generate a structured matrix of content topics across pillars and angles. |
| `score_headline` | Score a creator headline or hook (0–100) with dimension breakdown and tips. |
| `build_content_calendar` | Build a weekly publishing calendar balancing pillars, platforms, and formats. |
| `adapt_platform_format` | Adapt a core post draft to platform-specific constraints and conventions. |

## CLI Usage / 命令行用法

```text
python src/creator_topic_skill.py --list-tools
python src/creator_topic_skill.py --tool score_headline --args '{"headline":"How I Cut Editing Time by 50% Using 3 Templates"}'
python src/creator_topic_skill.py --tool adapt_platform_format --args '{"title":"3 Note Systems","body":"Pick one inbox. Review weekly. Archive old drafts.","platform":"xiaohongshu"}'
```

## Python API Example / Python 调用示例

```python
from src.creator_topic_skill import handle_tool

res = handle_tool("generate_topic_matrix", {"niche": "AI workflow", "pillars": ["Prompts", "Automation"], "language": "en"})
assert res["ok"] is True and res["result"]["topic_count"] == 12
```

## Links & License / 链接与许可证

- Portal: <https://superai.fan>
- Source: <https://github.com/superai-fan>
- License: MIT (`Copyright (c) 2026 SuperAI Open-Source Community`)
