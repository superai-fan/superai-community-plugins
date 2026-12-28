# Meeting Cost Calculator / 会议成本与异步ROI计算器

Pure-Python 3.12 stdlib meeting cost, recurring annual burn, decision-density ROI, and async-replacement calculator.
纯 Python 3.12 标准库会议成本、周期性年度消耗、决策密度 ROI 与异步协作替代计算插件。

- Homepage: <https://superai.fan/plugins/meeting-cost-calc>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Blended & Tiered Cost Modeling**: Computes attendee-hour cost from attendee count + blended rate or explicit role/tier hourly rates, including prep/context-switch overhead.
  **综合与分档成本核算**：支持统一时薪或按角色分档时薪，并计入会前准备与切换损耗。
- **Recurring Annual Burn**: Projects annual cost across `daily`, `weekly`, `biweekly`, `monthly`, `quarterly`, or `once` cadences.
  **周期性年度消耗测算**：按日/周/双周/月/季频次折算全年会议支出。
- **Decision Density & Async Advice**: Evaluates cost per decision and flags status-update, large-audience, or low-decision meetings for async-first conversion.
  **决策密度与异步建议**：计算单决策成本并推荐适合改为文档/异步同步的会议。
- **Calendar Batch Audit & Report**: Ranks an entire meeting portfolio by annual savings opportunity and renders Markdown or JSON reports.
  **日历批量审计与报告**：对会议清单按可节省成本排序并输出 Markdown/JSON 报告。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `calc_meeting_cost` | Calculate single-session and annualized cost with prep overhead and decision density. |
| `evaluate_async_replacement` | Assess whether a meeting should stay live, trim attendees, or switch to async. |
| `audit_calendar_portfolio` | Rank multiple recurring meetings by annual burn and projected async savings. |
| `simulate_meeting_savings` | Compare baseline vs trimmed duration/attendee/cadence scenario. |
| `render_cost_report` | Format a portfolio audit or single-meeting calc as Markdown or JSON. |

## CLI Usage / 命令行用法

```bash
python -m src.meeting_cost_calc --list-tools
python -m src.meeting_cost_calc --tool calc_meeting_cost --args '{"duration_minutes": 60, "attendee_count": 8, "hourly_rate": 95, "cadence": "weekly"}'
```

## Python API Example / Python 调用示例

```python
from src.meeting_cost_calc import handle_tool

out = handle_tool(
    "evaluate_async_replacement",
    {
        "title": "Weekly Status Sync",
        "duration_minutes": 60,
        "attendee_count": 10,
        "hourly_rate": 90,
        "cadence": "weekly",
        "meeting_type": "status_update",
        "decisions_expected": 0,
    },
)
print(out["ok"], out["result"]["recommendation"], out["result"]["estimated_annual_savings"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
