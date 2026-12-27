# Database Backup & PITR Verification Skill / 数据库备份与 PITR 恢复演练技能包

Offline database backup, PITR, and restore-verification skill built with pure Python 3.12 stdlib and zero network calls.

基于纯 Python 3.12 标准库的离线数据库备份、PITR 与恢复验证技能包，零网络调用，覆盖备份策略审计、WAL 归档、不可变防篡改副本、RPO/RTO 达标评估与恢复演练检查。

## Features / 核心特性
- **Backup policy auditor**: Check full-backup frequency, WAL/binlog archiving, immutability, cross-region copies, retention, and KMS separation.
- **RPO/RTO evaluator**: Compare actual archive lag and measured restore times against committed SLA objectives.
- **Restore drill checker**: Audit drill age, integrity checks, isolated restore env, app smoke queries, and runbook links.
- **Engine-tailored checklist**: Emit checklists for `postgres`, `mysql`, or `distributed_sql`.
- **Markdown sign-off report**: Combine all checks into a crisp backup readiness report.

## Tools / 工具列表
| Tool | Description |
| --- | --- |
| `audit_backup_policy` | Audit backup cadence, WAL archiving, immutability, cross-region copy, and encryption. |
| `evaluate_rpo_rto` | Compare measured archive lag and restore duration against RPO/RTO targets. |
| `audit_restore_drills` | Audit restore-drill cadence, integrity verification, isolation, and smoke tests. |
| `build_backup_checklist` | Generate a database backup & PITR verification checklist by engine type. |
| `render_backup_review` | Render a Markdown database backup & PITR review report. |

## CLI Usage / 命令行用法
```text
python -m src.db_backup_skill --list-tools
python -m src.db_backup_skill --tool evaluate_rpo_rto --args '{"rpo_target_min":15,"measured_archive_lag_min":4,"rto_target_min":60,"measured_restore_min":35}'
```

## Python API / Python 调用示例
```python
from src.db_backup_skill import handle_tool

res = handle_tool(
    "audit_backup_policy",
    {"full_backup_interval_hours": 24, "wal_archiving_enabled": True, "immutable_copy": True, "cross_region_copy": True, "encrypted_at_rest": True, "separate_kms_key": True, "retention_days": 30},
)
print(res["result"]["status"])
```

## License / 许可证
MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
