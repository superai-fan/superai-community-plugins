# Exam & Resume Coach Skill / 备考与简历辅导技能包

**ID:** `superai-exam-resume-skill`  
**Category:** 技能包  
**Execution Mode:** `skill_md`  
**Compat:** `superai`, `mcp`, `skill_md`, `dsh`  
**License:** MIT

## Overview / 简介

Exam & Resume Coach Skill combines an Agent Skill playbook (`SKILL.md`) with a pure-Python 3.12 stdlib engine for STAR resume bullet rewriting, weighted study schedule planning, essay rubric scoring, and resume-to-JD keyword matching.

备考与简历辅导技能包结合 `SKILL.md` 智能体指令与纯 Python 3.12 标准库实现，覆盖 STAR 简历改写、加权备考日程规划、作文/申论多维评分以及岗位关键词匹配。

## Features / 核心特性

- **STAR Bullet Rewriter / STAR 简历改写**: Detects weak passive verbs, checks quantified impact, scores bullet strength (0–100), and produces structured STAR drafts.
- **Study Schedule Planner / 备考日程规划**: Allocates daily study hours across weighted subjects with built-in review blocks and mock exam checkpoints.
- **Essay Rubric Scorer / 作文与申论评分**: Evaluates drafts on word count, thesis clarity, structure, evidence, and language variety.
- **Keyword Matcher / 关键词匹配器**: Compares resumes against target JDs or program descriptions to compute coverage and surface missing keywords.

## Tool Specs / 工具接口 (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `rewrite_star_bullet` | Analyze and rewrite a resume bullet into STAR format with strength scoring. |
| `plan_study_schedule` | Generate a multi-day weighted study plan with review and mock checkpoints. |
| `score_essay_rubric` | Score an essay against a 5-dimension rubric (0–100) with revision tips. |
| `match_keywords` | Match a resume against job/program text or explicit target keywords. |

## CLI Usage / 命令行用法

```text
python src/exam_resume_skill.py --list-tools
python src/exam_resume_skill.py --tool rewrite_star_bullet --args '{"bullet":"Responsible for improving API latency"}'
python src/exam_resume_skill.py --tool plan_study_schedule --args '{"subjects":[{"name":"行测","weight":50},{"name":"申论","weight":50}],"days":7,"hours_per_day":4}'
```

## Python API Example / Python 调用示例

```python
from src.exam_resume_skill import handle_tool

res = handle_tool("match_keywords", {"resume_text": "Built Python SQL ETL pipelines", "target_keywords": ["Python", "SQL", "Docker"]})
assert res["ok"] is True and res["result"]["missing_keywords"] == ["Docker"]
```

## Links & License / 链接与许可证

- Portal: <https://superai.fan>
- Source: <https://github.com/superai-fan>
- License: MIT (`Copyright (c) 2026 SuperAI Open-Source Community`)
