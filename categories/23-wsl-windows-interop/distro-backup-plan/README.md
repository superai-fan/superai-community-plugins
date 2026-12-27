# WSL Distro Snapshot & Backup Rotation Planner (`distro-backup-plan`)

WSL 发行版快照与备份轮转规划器 — pure Python 3.12 stdlib MCP plugin for WSL snapshot lifecycle planning.

## Overview / 简介

`distro-backup-plan` provides offline planning and verification tools for WSL distro backups: Grandfather-Father-Son (GFS) retention rotation, compression ratio and disk-quota forecasting, SHA-256 restore checklists, and backup manifest integrity auditing.

本插件纯离线运行（零文件写入、零子进程），提供 WSL 发行版备份的 GFS 祖父-父-子轮转规划、压缩比与磁盘配额预测、SHA-256 恢复校验清单以及备份清单完整性核验能力。

## MCP Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `plan_gfs_rotation` | Classify snapshots into `keep` (daily/weekly/monthly/yearly) and `prune` tiers and calculate reclaimed space. | 将快照分类为 `keep`（日/周/月/年）与 `prune` 层级，并计算可回收空间。 |
| `estimate_quota_and_compression` | Model compressed archive footprints, growth projections, and disk-quota breach warnings. | 模拟不同压缩算法与工作负载下的备份体积、增长预测与配额告警。 |
| `build_restore_checklist` | Generate a structured SHA-256 restore verification checklist with pre-flight and post-restore gates. | 生成包含前置检查、校验与恢复后验证门禁的结构化 SHA-256 恢复清单。 |
| `verify_backup_manifest` | Compare expected manifest records against observed archives for missing files, hash drift, size drift, and staleness. | 对比预期清单与实际归档记录，检测缺失文件、哈希不一致、体积漂移与过期备份。 |

## CLI Usage / 命令行用法

```bash
python -m src.distro_backup_plan --list-tools

python -m src.distro_backup_plan --tool plan_gfs_rotation --args '{"snapshots": [{"id": "s1", "distro": "ubuntu", "created_at": "2026-12-26", "size_gb": 12.0}], "daily_keep": 7, "weekly_keep": 4, "monthly_keep": 6}'

python -m src.distro_backup_plan --tool estimate_quota_and_compression --args '{"distros": [{"distro": "ubuntu", "raw_gb": 40, "workload_type": "code", "monthly_growth_gb": 3}], "compression": "zstd", "quota_gb": 120, "retention_copies": 4}'

python -m src.distro_backup_plan --tool build_restore_checklist --args '{"backup_id": "bk-20261226", "distro": "ubuntu", "archive_name": "ubuntu-20261226.tar.zst", "target_dir": "e:/wsl-backups/restore", "expected_sha256": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"}'

python -m src.distro_backup_plan --tool verify_backup_manifest --args '{"manifest": [], "observed": [], "reference_date": "2026-12-26", "max_age_days": 14}'
```

All Windows paths use forward slashes (such as `e:/wsl-backups/restore`).
