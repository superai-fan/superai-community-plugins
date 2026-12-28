---
name: migration-cutover
description: Blue-green, dual-write, and maintenance-window cutover playbook skill: verify freeze checklists, row-count reconciliation gates, rollback trigger timers, and comms milestones. / 蓝绿、双写与维护窗口迁移割接手册技能包。
---

# Migration Cutover Playbook Skill / 迁移割接手册技能包

Use this skill to plan, gate, and execute high-stakes **production cutovers** (`blue_green`, `dual_write`, or `maintenance_window`) safely.
在策划、审批和执行高风险**生产迁移割接**（蓝绿、双写、维护窗口）时使用本技能。

## Cutover Principles / 割接原则

1. **Freeze Before Flip / 切换前冻结**: Enforce deploy freeze, verify snapshots, confirm staffed bridge, and notify stakeholders before touching traffic.
2. **Reconcile Data Objectively / 客观数据对账**: Gate traffic cutover on row-count parity and checksum match between source and target.
3. **Pre-Commit to Rollback Timers / 预设回滚倒计时**: Agree on the exact minute (`point_of_no_return_min`) where unresolved issues trigger automatic rollback.
4. **Communicate Milestones / 按节点同步**: Send updates at `T-24h`, `T-0` (start), `cutover complete`, and `all-clear` (or `rollback`).

## Recommended Workflow / 推荐工作流

1. **Build Cutover Plan (`build_cutover_plan`)**: Generate steps, freeze checklist, rollback timer, and comms milestones for `blue_green`, `dual_write`, or `maintenance_window`.
2. **Audit Freeze Checklist (`audit_freeze_checklist`)**: Verify every prerequisite is signed off before opening the window.
3. **Check Reconciliation Gate (`check_reconciliation_gate`)**: Compare source/target row counts and checksums (`pass` vs `block`).
4. **Evaluate Cutover Timers (`evaluate_cutover_timers`)**: Check elapsed minutes against total window and rollback threshold (`proceed`/`hold`/`trigger_rollback`).
5. **Render Playbook (`render_cutover_playbook`)**: Emit a crisp Markdown cutover execution playbook.

## Example / 示例

```python
from src.migration_cutover import handle_tool

gate = handle_tool(
    "check_reconciliation_gate",
    {"source_rows": 100000, "target_rows": 100000, "source_checksum": "abc123", "target_checksum": "abc123"},
)
print(gate["result"]["status"])
```
