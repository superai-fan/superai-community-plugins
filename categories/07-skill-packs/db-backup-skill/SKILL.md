---
name: db-backup-skill
description: Bilingual database backup, PITR, and restore-verification skill for auditing RPO/RTO targets, WAL archiving, immutable copies, restore-drill cadence, and encryption checklists.
---

# Database Backup & PITR Verification Skill / 数据库备份与 PITR 恢复演练技能包

## When to Use / 适用场景
- Before promoting a production database cluster to tier-0/tier-1 criticality.
- Verifying point-in-time recovery (PITR), ransomware-resistant immutable backups, and quarterly restore drills.
- 在核心数据库上线、容灾合规审计或定期恢复演练复盘时使用。

## Workflow / 标准评审流程
1. **Audit Backup Policy / 审计备份策略**: Call `audit_backup_policy` to verify full-backup cadence, WAL/binlog archiving, cross-region replication, immutable/WORM retention, and encryption with separated KMS keys.
2. **Evaluate RPO & RTO / 评估 RPO 与 RTO**: Call `evaluate_rpo_rto` comparing measured archive lag and restore duration against committed targets.
3. **Audit Restore Drills / 审计恢复演练**: Call `audit_restore_drills` for drill recency, checksum verification, isolated sandbox restores, application smoke tests, and runbook links.
4. **Build Tailored Checklist / 生成定制清单**: Call `build_backup_checklist` for PostgreSQL, MySQL, or distributed SQL clusters.
5. **Render Review Report / 输出评审报告**: Call `render_backup_review` to generate a Markdown sign-off report (`READY`, `CONDITIONAL`, or `BLOCKED`).

## Review Rubric / 评审检查表
- [ ] **3-2-1 + immutable**: Encrypted full + WAL backups stored cross-region with immutable/object-lock retention.
- [ ] **Measured RPO/RTO**: Actual archive lag <= RPO and full restore drill <= RTO.
- [ ] **Proven restores**: Automated/scheduled restore drill within 90 days verified with integrity checks and smoke queries.
- [ ] **Key separation**: Backup encryption keys isolated from primary compute admin roles.

## Example / 调用示例
```json
{
  "tool": "audit_backup_policy",
  "args": {
    "full_backup_interval_hours": 24,
    "wal_archiving_enabled": true,
    "immutable_copy": true,
    "cross_region_copy": true,
    "encrypted_at_rest": true,
    "separate_kms_key": true,
    "retention_days": 35
  }
}
```
