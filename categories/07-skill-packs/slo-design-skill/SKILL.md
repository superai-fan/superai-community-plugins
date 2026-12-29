---
name: slo-design-skill
description: SRE SLI/SLO and error-budget design skill for validating user-journey SLIs, targets, and rolling windows; computing error budgets and multi-burn-rate alert thresholds; scoring SLO quality; and rendering Markdown specs. / SRE SLI/SLO 与错误预算设计技能包。
---

# SLO Design Skill / SLI/SLO 设计技能包

Use this skill when designing, reviewing, or calibrating **SLIs, SLOs, error budgets, and multi-window burn-rate alerts** for critical user journeys.
在为关键用户旅程设计、评审或校准 **SLI、SLO、错误预算及多窗口燃尽率告警**时使用本技能。

## Core Principles / 核心原则

1. **Measure User Happiness / 度量用户体感**: Define SLIs as `good_events / total_events` along real user journeys (`availability`, `latency`, `freshness`, `correctness`).
2. **Never Target 100% / 绝不设定 100%**: 100% reliability leaves zero error budget for deployments or maintenance. Leave explicit budget for safe iteration.
3. **Alert on Burn Rate / 基于燃尽率告警**: Prefer multi-window multi-burn-rate alerts (fast `14.4x` page, medium `6x` page, slow `3x`/`1x` ticket) over noisy static error spikes.
4. **Act When Exhausted / 预算耗尽有预案**: Document what pauses or shifts to reliability work when error budget reaches 0%.

## Recommended Workflow / 推荐工作流

1. **Validate SLO Spec (`validate_slo_spec`)**: Verify user journey, numerator/denominator, target bounds (`< 100%`), rolling window (`7`-`90` days), owner, and exhaustion playbook.
2. **Compute Error Budget (`compute_error_budget`)**: Calculate budget %, allowed downtime minutes, remaining budget, and observed burn rate.
3. **Build Burn-Rate Alerts (`build_burn_rate_alerts`)**: Generate multi-window alerting thresholds tuned to `target_pct`.
4. **Score Quality (`score_slo_quality`)**: Score SLO completeness (0-100, Grade `A`-`D`) with actionable improvements.
5. **Emit Spec (`render_slo_spec`)**: Export a clean Markdown SLI/SLO specification ready for team sign-off.

## Example / 示例

```python
from src.slo_design_skill import handle_tool

budget = handle_tool(
    "compute_error_budget",
    {"target_pct": 99.9, "window_days": 30, "observed_error_pct": 0.05},
)
print(budget["result"]["budget_minutes"], budget["result"]["burn_rate"])
```
