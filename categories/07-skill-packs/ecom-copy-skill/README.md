# E-Commerce Copywriting Skill / 电商卖点文案技能包

**ID:** `superai-ecom-copy-skill`  
**Category:** 技能包  
**Execution Mode:** `skill_md`  
**Compat:** `superai`, `mcp`, `skill_md`, `dsh`  
**License:** MIT

## Overview / 简介

E-Commerce Copywriting Skill combines an Agent Skill playbook (`SKILL.md`) with a pure-Python 3.12 stdlib engine for AIDA/PAS/FAB selling-point copy generation, marketplace title SEO scoring, and advertising compliance forbidden-word linting in both English and Chinese.

电商卖点文案技能包结合 `SKILL.md` 智能体指令与纯 Python 3.12 标准库实现，提供 AIDA/PAS/FAB 卖点文案生成、商品标题 SEO 评分以及中英文广告合规违禁词预检能力。

## Features / 核心特性

- **AIDA / PAS / FAB Engine / 多框架文案引擎**: Turns verified product facts into structured bilingual copy blocks and ready-to-publish Markdown.
- **Title SEO Scorer / 商品标题 SEO 评分**: Scores length, keyword coverage, numeric specs, scenario triggers, and anti-stuffing hygiene (0–100).
- **Compliance Forbidden-Word Linter / 违禁词合规检测**: Detects absolute superlatives, unsubstantiated health/medical claims, fake urgency, and guaranteed-effect wording with safer replacements.

## Tool Specs / 工具接口 (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `generate_copy` | Generate structured AIDA, PAS, or FAB e-commerce copy from product facts. |
| `score_title_seo` | Score an e-commerce product title (0–100) with dimension breakdown and tips. |
| `lint_forbidden_words` | Scan copy text for advertising compliance risks and suggest safer rewrites. |

## CLI Usage / 命令行用法

```text
python src/ecom_copy_skill.py --list-tools
python src/ecom_copy_skill.py --tool generate_copy --args '{"product_name":"AirClean Mini","framework":"FAB","features":["HEPA H13 filter"],"benefits":["cleaner bedroom air"]}'
python src/ecom_copy_skill.py --tool score_title_seo --args '{"title":"AirClean Mini 35W HEPA Air Purifier for Bedroom","keywords":["air purifier","HEPA"]}'
python src/ecom_copy_skill.py --tool lint_forbidden_words --args '{"text":"The #1 cure for allergies forever!"}'
```

## Python API Example / Python 调用示例

```python
from src.ecom_copy_skill import handle_tool

res = handle_tool("lint_forbidden_words", {"text": "全网第一，100%根治"})
assert res["ok"] is True and res["result"]["issue_count"] >= 2
```

## Links & License / 链接与许可证

- Portal: <https://superai.fan>
- Source: <https://github.com/superai-fan>
- License: MIT (`Copyright (c) 2026 SuperAI Open-Source Community`)
