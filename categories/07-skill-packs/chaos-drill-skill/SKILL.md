---
name: chaos-drill-skill
description: Resilience and chaos game-day planning skill: define steady-state hypotheses, blast-radius guards, abort triggers, fault scenarios, and post-drill scoring; validate safety gates and render Markdown game-day sheets. / 韧性与混沌演练规划技能包。
---

# Chaos Game-Day Skill / 混沌演练技能包

Use this skill to plan, gate, execute, and score controlled **resilience / chaos engineering game days** without endangering customer reliability.
在策划、安全审批、执行和复盘**韧性/混沌演练（Game Day）**时使用本技能。

## Safety-First Principles / 安全优先原则

1. **Start with a Hypothesis / 先立稳态假设**: Quantify measurable steady-state SLIs (success rate, p95 latency, queue lag) before injecting any fault.
2. **Bound Blast Radius / 限制爆炸半径**: Start in `staging`, cap affected traffic (`<= 5%` in canary/prod), and exclude peak business hours.
3. **Automate Abort Triggers / 自动熔断中止**: Define objective stop thresholds and verify the kill switch works before starting.
4. **Learn, Never Surprise / 重在学习而非惊吓**: Assign a game-day lead, scribe, and observer team; capture surprises as follow-up engineering tasks.

## Recommended Workflow / 推荐工作流

1. **Select Scenario (`list_fault_scenarios`)**: Pick a safe fault scenario (`latency_injection`, `dependency_blackhole`, `instance_termination`, `dns_delay`, `cpu_saturation`, `queue_backlog`) suited to the target environment.
2. **Draft Game-Day Plan (`create_gameday_plan`)**: Document steady-state hypothesis, blast-radius caps, abort triggers, duration, and roles.
3. **Validate Safety Gates (`validate_safety_gates`)**: Verify all mandatory guards pass (`approved` vs `blocked`) before the drill window opens.
4. **Score Post-Drill Result (`score_drill_result`)**: Record whether steady state held, detection/recovery latency, abort behavior, and surprises discovered.
5. **Publish Sheet (`render_gameday_sheet`)**: Export a clean Markdown game-day execution and scorecard sheet.

## Safety Gate Checklist / 安全门禁清单

- [ ] Measurable steady-state hypothesis documented.
- [ ] Blast radius explicitly bounded (<= 25% staging, <= 5% canary/prod).
- [ ] Automated abort trigger threshold defined.
- [ ] Instant kill switch / stop command verified.
- [ ] Drill scheduled outside peak traffic window.
- [ ] Dedicated lead and observer handles assigned.

## Example / 示例

```python
from src.chaos_drill_skill import handle_tool

plan = handle_tool(
    "create_gameday_plan",
    {
        "title": "Checkout downstream latency drill",
        "scenario": "latency_injection",
        "environment": "staging",
        "target_service": "checkout-api",
        "blast_radius_pct": 10,
        "lead": "@sre-lead",
        "staging_verified": True,
    },
)
print(plan["result"]["safety"]["approved"])
```
