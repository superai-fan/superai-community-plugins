---
name: dr-failover-skill
description: Disaster Recovery (DR) RTO/RPO runbook and failover-drill skill: validate backup integrity cadence, split-brain guards, DNS TTL readiness, RTO/RPO compliance, and post-drill gap scoring. / 灾难恢复（DR）RTO/RPO 与切换演练技能包。
---

# DR Failover Runbook Skill / 容灾切换演练技能包

Use this skill when designing, auditing, or scoring **Disaster Recovery (DR)** plans, **RTO/RPO** targets, and regional failover drills.
在设计、审计或演练评分**灾难恢复（DR）预案**、**RTO/RPO** 指标及多区域切换手册时使用本技能。

## Core DR Principles / 核心容灾原则

1. **Untested Backups Don't Count / 未经恢复验证的备份不可信**: Verify periodic restore tests inside a clean isolated target.
2. **Backup Interval <= RPO / 备份间隔不大于 RPO**: Ensure snapshot/WAL cadence actually meets the promised data-loss ceiling.
3. **Prevent Split-Brain / 严防脑裂**: Enforce fencing tokens, quorum leases, or verified primary shutdown before promoting standbys.
4. **Low DNS TTL Before Cutover / 提前降低 DNS TTL**: Keep failover DNS TTL low enough (e.g., `<= 60s`) so traffic converges within `RTO`.
5. **Plan Failback Too / 同时规划回切**: Document data resync and safe return to the primary region after recovery.

## Recommended Workflow / 推荐工作流

1. **Audit DR Plan (`audit_dr_plan`)**: Validate RTO/RPO, backup interval, restore freshness, DNS TTL, split-brain guards, ownership, and failback documentation.
2. **Audit Backup Cadence (`audit_backup_cadence`)**: Check backup frequency vs RPO, cross-region copies, encryption, and immutability.
3. **Check RTO/RPO Compliance (`check_rto_rpo`)**: Compare drill actuals against target ceilings and report margins.
4. **Score Post-Drill Gaps (`score_dr_drill`)**: Produce a 0-100 readiness score (`A`-`D`) and verdict (`dr_ready`/`needs_hardening`/`critical_gap`).
5. **Render DR Runbook (`render_dr_runbook`)**: Export a clean Markdown DR runbook & drill scorecard.

## Example / 示例

```python
from src.dr_failover_skill import handle_tool

out = handle_tool(
    "check_rto_rpo",
    {"target_rto_minutes": 30, "actual_rto_minutes": 22, "target_rpo_minutes": 15, "actual_rpo_minutes": 10},
)
print(out["result"]["all_met"])
```
