# Contract Clause Checklist Skill / 合同条款自查技能包

**ID:** `superai-legal-contract-skill`  
**Category:** 技能包  
**Execution Mode:** `skill_md`  
**Compat:** `superai`, `mcp`, `skill_md`, `dsh`  
**License:** MIT

> **Disclaimer / 免责声明**: Educational checklist aid only — **NOT legal advice / 非正式法律意见**. Always consult qualified legal counsel before signing any binding agreement.

## Overview / 简介

Contract Clause Checklist Skill combines an Agent Skill playbook (`SKILL.md`) with a pure-Python 3.12 stdlib analyzer for plain-language contract clause checklists (liability, IP, payment, termination, confidentiality, and more), redline risk highlighting, and bilingual English/Chinese summaries.

合同条款自查技能包结合 `SKILL.md` 智能体指令与纯 Python 3.12 标准库实现，提供责任限制、知识产权、付款、终止与保密等核心条款清点、红线风险提示及中英文双语摘要（非正式法律意见）。

## Features / 核心特性

- **Clause Checklist Analyzer / 核心条款清点**: Checks 9 foundational contract clause categories and extracts matched snippets with plain-language explanations.
- **Redline Risk Highlighter / 红线风险提示**: Highlights high/medium/low risk triggers (unlimited liability, unilateral changes, auto-renewal, broad IP assignment, uncapped penalties) with negotiation prompts.
- **Bilingual Summary Builder / 中英文双语摘要**: Produces executive checklists in English and 中文 with tailored questions for legal counsel.

## Tool Specs / 工具接口 (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `analyze_clauses` | Check contract text against 9 plain-language clause categories with excerpts and missing flags. |
| `highlight_redlines` | Scan contract text for common high/medium/low risk redline triggers and negotiation prompts. |
| `build_bilingual_summary` | Build an English + 中文 summary combining clause coverage, redlines, and counsel questions. |

## CLI Usage / 命令行用法

```text
python src/legal_contract_skill.py --list-tools
python src/legal_contract_skill.py --tool analyze_clauses --args '{"text":"Payment is due within 30 days. Either party may terminate on 30 days notice."}'
python src/legal_contract_skill.py --tool highlight_redlines --args '{"text":"Provider assumes unlimited liability and this agreement renews automatically."}'
```

## Python API Example / Python 调用示例

```python
from src.legal_contract_skill import handle_tool

res = handle_tool("build_bilingual_summary", {"text": "Confidential information must be kept secret for 3 years. Payment within 30 days."})
assert res["ok"] is True and "NOT legal advice" in res["result"]["disclaimer_en"]
```

## Links & License / 链接与许可证

- Portal: <https://superai.fan>
- Source: <https://github.com/superai-fan>
- License: MIT (`Copyright (c) 2026 SuperAI Open-Source Community`)
