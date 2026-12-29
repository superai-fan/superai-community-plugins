# Tech Debt Register Skill / 技术债台账技能包

Pure-Python 3.12 stdlib technical debt register auditor, WSJF/ICE/interest-rate prioritizer, sprint paydown planner, and quarterly report builder.
纯 Python 3.12 标准库实现的技术债台账与优先级偿还规划技能包。

- Homepage: <https://superai.fan/plugins/tech-debt-skill>
- License: MIT

## Features / 核心功能

- **WSJF / ICE / Interest Scoring**: Ranks debt items objectively using weighted shortest job first, ICE, or monthly drag-to-effort interest ratio.
  **多模型评分排序**：支持 WSJF、ICE 与利息率三种量化排序模型。
- **Module Hotspot Grouping**: Aggregates item count, effort days, and monthly interest hours by module and category.
  **模块热点聚合**：识别最消耗维护成本的关键模块。
- **Sprint Paydown Planner**: Packs highest-value debt into a fixed sprint capacity budget and reports retired interest hours.
  **迭代偿还分配**：在固定研发预算内挑选最高回报的偿还项。
- **Register Hygiene Audit**: Flags entries lacking owners, modules, effort estimates, or acceptance criteria.
  **台账卫生度审计**：确保条目可追踪、可估时、可验收。
- **Quarterly Markdown Report**: Exports a ready-to-share quarterly debt summary report.
  **季度报告导出**：输出规范 Markdown 技术债季度报告。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `score_debt_items` | Score and rank debt items using WSJF, ICE, or interest-rate formulas. |
| `group_by_module` | Aggregate technical debt count, effort, and interest by module. |
| `plan_sprint_paydown` | Pack top-priority debt items into a sprint capacity budget. |
| `audit_debt_register` | Audit debt entries for missing owners, estimates, and criteria. |
| `render_quarterly_report` | Render a Markdown quarterly technical debt report. |

## CLI Usage / 命令行用法

```bash
python -m src.tech_debt_skill --list-tools
python -m src.tech_debt_skill --tool score_debt_items --args '{"method": "ice", "items": [{"id": "TD-1", "title": "Fix flaky job", "impact": 8, "confidence": 9, "ease": 7}]}'
```

## Python API Example / Python 调用示例

```python
from src.tech_debt_skill import handle_tool

out = handle_tool("plan_sprint_paydown", {"capacity_days": 5, "items": [{"id": "TD-1", "title": "Add indexes", "effort_days": 2, "business_value": 8, "time_criticality": 8, "risk_reduction": 9}]})
print(out["ok"], out["result"]["selected_ids"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
