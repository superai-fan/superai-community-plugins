# Product PRD & RICE Skill / 产品 PRD 与优先级技能包

**ID:** `superai-product-prd-skill`  
**Category:** 技能包  
**Execution Mode:** `skill_md`  
**Compat:** `superai`, `mcp`, `skill_md`, `SuperAI`  
**License:** MIT

## Overview / 简介

Product PRD & RICE Skill combines an Agent Skill playbook (`SKILL.md`) with a pure-Python 3.12 stdlib engine for drafting structured PRDs, ranking roadmap items via RICE scoring, and generating categorized edge-case checklists.

产品 PRD 与优先级技能包结合 `SKILL.md` 智能体指令与纯 Python 3.12 标准库实现，提供结构化 PRD 起草、RICE 需求优先级排序与边界异常用例清单生成。

## Features / 核心特性

- **Structured PRD Drafter / PRD 文档起草**: Produces problem statements, goals/non-goals, user stories, Given/When/Then acceptance criteria, and risk mitigations in JSON + Markdown.
- **RICE Prioritizer / RICE 优先级排序**: Computes `(Reach * Impact * Confidence) / Effort`, assigns priority tiers (`P0`–`Backlog`), and flags low-confidence items.
- **Edge-Case Checklist / 边界用例清单**: Tailors engineering & QA checklists based on feature traits (`auth`, `payment`, `realtime`, `upload`, `i18n`, `mobile`).

## Tool Specs / 工具接口 (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `draft_prd` | Draft a structured PRD document (JSON + Markdown) with user stories, acceptance criteria, and risks. |
| `prioritize_rice` | Rank initiatives by RICE score and assign priority tiers with confidence flags. |
| `generate_edge_cases` | Generate a categorized edge-case checklist tailored to feature characteristics. |

## CLI Usage / 命令行用法

```text
python src/product_prd_skill.py --list-tools
python src/product_prd_skill.py --tool prioritize_rice --args '{"items":[{"name":"SSO Login","reach":1000,"impact":2,"confidence":0.8,"effort":2}]}'
python src/product_prd_skill.py --tool generate_edge_cases --args '{"feature_name":"Invoice Export","traits":["auth","upload"]}'
```

## Python API Example / Python 调用示例

```python
from src.product_prd_skill import handle_tool

res = handle_tool("prioritize_rice", {"items": [{"name": "Search v2", "reach": 500, "impact": 3, "confidence": 0.9, "effort": 1.5}]})
assert res["ok"] is True and res["result"]["ranked"][0]["tier"] == "P0"
```

## Links & License / 链接与许可证

- Portal: <https://superai.fan>
- Source: <https://github.com/superai-fan>
- License: MIT (`Copyright (c) 2026 SuperAI Open-Source Community`)
