---
name: tech-debt-skill
description: Technical debt register and prioritization skill: score items via WSJF, ICE, or interest-rate formulas; group by module/risk; plan sprint paydown allocations; and render quarterly Markdown debt reports. / 技术债台账与偿还规划技能包。
---

# Tech Debt Register Skill / 技术债台账技能包

Use this skill to inventory, quantify, prioritize, and schedule **technical debt paydown** across sprints and quarterly plans.
在盘点、量化、排序及排期**技术债偿还计划（Technical Debt Register）**时使用本技能。

## Prioritization Models / 优先级模型

- **WSJF (Weighted Shortest Job First)**: `(business_value + time_criticality + risk_reduction) / effort_days`.
- **ICE**: `impact * confidence * ease` (each 1-10).
- **Interest Rate**: `monthly_interest_hours / max(1, effort_days * 8)` — highlights high-drag debt paying back fastest.

## Recommended Workflow / 推荐工作流

1. **Audit Register Hygiene (`audit_debt_register`)**: Verify every entry has an owner, module, category, effort estimate, and measurable paydown goal.
2. **Score & Rank (`score_debt_items`)**: Rank debt items using `wsjf`, `ice`, or `interest`.
3. **Find Hotspots (`group_by_module`)**: Aggregate total effort days and monthly interest hours per module and risk level.
4. **Allocate Sprint Budget (`plan_sprint_paydown`)**: Greedily pack top-scoring debt items into a fixed paydown budget (e.g., 20% of sprint capacity).
5. **Render Quarterly Report (`render_quarterly_report`)**: Emit a clean Markdown executive/engineering report for planning reviews.

## Example / 示例

```python
from src.tech_debt_skill import handle_tool

res = handle_tool(
    "score_debt_items",
    {
        "method": "wsjf",
        "items": [
            {"id": "TD-1", "title": "Split monolith billing job", "module": "billing", "business_value": 8, "time_criticality": 7, "risk_reduction": 9, "effort_days": 3},
            {"id": "TD-2", "title": "Upgrade legacy test runner", "module": "ci", "business_value": 5, "time_criticality": 4, "risk_reduction": 5, "effort_days": 5},
        ],
    },
)
print(res["result"]["ranked"][0]["id"])
```
