---
name: multi-region-kit
description: Bilingual multi-region active-active and active-passive architecture review skill for auditing data residency, replication lag, quorum split-brain guards, DNS failover, and cost matrices.
---

# Multi-Region Architecture Review Kit / 多区域容灾架构评审技能包

## When to Use / 适用场景
- Designing active-active or active-passive deployments across two or more cloud regions.
- Auditing regional failover drills, residency rules, split-brain protection, or cross-region egress budgets.
- 在规划多区域双活/主备架构、数据本地化合规评审、防脑裂仲裁与故障切换演练时使用。

## Workflow / 标准评审流程
1. **Audit Data Residency / 审计数据驻留**: Call `audit_data_residency` to verify every regulated dataset stays within allowed jurisdictions and cross-region backups respect residency boundaries.
2. **Evaluate Replication & Quorum / 评估复制与仲裁**: Call `evaluate_replication_quorum` to check replication lag vs RPO, odd witness/quorum counts, fencing tokens, and conflict resolution rules.
3. **Audit DNS Failover / 审计 DNS 切换**: Call `audit_dns_failover` to validate low failover TTL, health-check cadence, automated promotion safety, and recent drill recency.
4. **Estimate Cost Matrix / 测算多区成本矩阵**: Call `estimate_multiregion_cost` to model baseline compute, standby multiplier, cross-region replication egress, and storage amplification.
5. **Render Review Report / 输出评审报告**: Call `render_multiregion_review` to produce a Markdown sign-off report with `READY`, `CONDITIONAL`, or `BLOCKED` status.

## Review Rubric / 评审检查表
- [ ] **Residency enforced**: No regulated PII or financial records replicate outside approved jurisdictions.
- [ ] **Split-brain guarded**: Active-active or automated failover uses odd quorum/witness nodes plus fencing tokens.
- [ ] **Lag within RPO**: Observed/expected replication lag stays well below the committed RPO target.
- [ ] **DNS failover proven**: TTL <= 60s, independent health checks configured, and failover drilled within 180 days.
- [ ] **Transparent cost uplift**: Cross-region egress and standby compute delta budgeted before sign-off.

## Example / 调用示例
```json
{
  "tool": "evaluate_replication_quorum",
  "args": {
    "topology": "active_active",
    "region_count": 2,
    "has_witness_arbiter": true,
    "replication_lag_sec": 4,
    "rpo_target_sec": 15,
    "fencing_enabled": true,
    "conflict_policy": "crdt"
  }
}
```
