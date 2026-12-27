---
name: capacity-plan-kit
description: Traffic and storage capacity planning skill: forecast QPS, storage, and bandwidth growth under linear/compound scenarios, compute N+1 redundancy headroom, flag exhaustion dates, and render capacity memos. / 流量与存储容量规划技能包。
---

# Capacity Planning Skill Kit / 容量规划技能包

Use this skill during quarterly infrastructure reviews, major launch readiness checks, or storage/QPS scaling forecasts.
在季度容量评审、大促/重大发布准备或存储与 QPS 扩容预测时使用本技能。

## Core Principles / 核心原则

1. **Plan for N+1 Failure / 预留 N+1 冗余**: Never size clusters assuming 100% of nodes stay healthy simultaneously.
2. **Model Multiple Scenarios / 多场景建模**: Evaluate `baseline`, `expected`, and `surge` growth rather than a single optimistic curve.
3. **Keep Safe Headroom / 保持安全余量**: Trigger procurement/scaling at 70%-80% utilization so lead times finish well before saturation.
4. **Track Exhaustion Dates / 明确耗尽日期**: Express risks as concrete calendar dates rather than abstract percentages.

## Recommended Workflow / 推荐工作流

1. **Forecast Growth (`forecast_growth`)**: Project `current` QPS, storage (GB), or bandwidth (Mbps) across 6-24 months using `linear` or `compound` models.
2. **Check N+1 Headroom (`compute_redundancy_headroom`)**: Compute effective capacity after losing `k` nodes and recommend node count for target utilization.
3. **Flag Exhaustion (`estimate_exhaustion`)**: Pinpoint month and approximate date for warning (80%) and exhaustion (100%) thresholds.
4. **Compare Scenarios (`compare_scenarios`)**: Stress-test capacity across `baseline`, `expected`, and `surge` growth curves.
5. **Render Memo (`render_capacity_memo`)**: Export a clean Markdown capacity planning memo ready for leadership sign-off.

## Example / 示例

```python
from src.capacity_plan_kit import handle_tool

out = handle_tool(
    "estimate_exhaustion",
    {"current": 450, "capacity": 1000, "monthly_growth_pct": 12, "model": "compound", "start_date": "2027-01-01"},
)
print(out["result"]["exhaustion_date"])
```
