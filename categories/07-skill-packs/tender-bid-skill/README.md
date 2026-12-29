# Tender & Bid Proposal Skill / 招投标应标分析技能包

**ID:** `superai-tender-bid-skill`  
**Category:** 技能包  
**Execution Mode:** `skill_md`  
**Compat:** `superai`, `mcp`, `skill_md`, `SuperAI`  
**License:** MIT

## Overview / 简介

Tender & Bid Proposal Skill pairs an Agent Skill playbook (`SKILL.md`) with a pure-Python 3.12 stdlib engine for extracting RFP/tender requirements, building weighted scoring-matrix checklists, drafting bid outlines, and verifying proposal responsiveness.

招投标应标分析技能包结合 `SKILL.md` 智能体指令与纯 Python 3.12 标准库引擎，提供招标条款提取、加权评分矩阵清单构建、标书大纲生成与响应性核查能力。

## Features / 核心特性

- **Requirement Extractor / 条款提取器**: Classifies mandatory (`★`/`必须`/`shall`), scored, qualification, timeline, and budget requirements with stable IDs (`REQ-001`, ...).
- **Scoring-Matrix Builder / 评分矩阵清单**: Validates total weights against 100, categorizes scoring items, and attaches evidence checklists.
- **Bid Outline Drafter / 标书大纲起草**: Generates bilingual proposal outlines with mapped requirement IDs.
- **Responsiveness Checker / 响应性检查**: Computes coverage ratio and highlights missing mandatory disqualification risks.

## Tool Specs / 工具接口 (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `extract_requirements` | Extract categorized requirements from tender/RFP text with IDs and priority tags. |
| `build_scoring_matrix` | Build a weighted scoring-matrix checklist and validate total points. |
| `draft_bid_outline` | Draft a structured bid response outline mapped to requirement IDs. |
| `check_responsiveness` | Check proposal text coverage against a list of requirements. |

## CLI Usage / 命令行用法

```text
python src/tender_bid_skill.py --list-tools
python src/tender_bid_skill.py --tool extract_requirements --args '{"text":"★ Bidders must provide ISO 27001 certification.\nDeadline: 2026-06-30."}'
python src/tender_bid_skill.py --tool build_scoring_matrix --args '{"criteria":[{"name":"Technical Solution","weight":60},{"name":"Price","weight":40}]}'
```

## Python API Example / Python 调用示例

```python
from src.tender_bid_skill import handle_tool

res = handle_tool("extract_requirements", {"text": "★ 投标人必须具备三级等保资质。"})
assert res["ok"] is True and res["result"]["mandatory_count"] == 1
```

## Links & License / 链接与许可证

- Portal: <https://superai.fan>
- Source: <https://github.com/superai-fan>
- License: MIT (`Copyright (c) 2026 SuperAI Open-Source Community`)
