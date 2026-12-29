# WSL Virtual-Disk & Cache Cleanup Planner (`wsl-disk-budget`)

WSL 虚拟磁盘膨胀与缓存清理规划器 — pure Python 3.12 stdlib MCP plugin for WSL virtual-disk hygiene and dry-run cleanup planning.

## Overview / 简介

`wsl-disk-budget` inspects directory-size snapshots offline with zero filesystem mutations. It classifies folders into regenerable caches, build artifacts, logs/temp data, container layers, and protected user data; computes VHDX compaction headroom (allocated virtual-disk size vs used ext4 size vs post-cleanup size); checks storage budgets; and emits reversible dry-run cleanup manifests prioritized by reclaimed GB and safety tier.

本插件纯离线运行（零文件删除、零子进程），分析目录体积快照并分类为可再生缓存、构建产物、日志/临时文件、容器镜像层与受保护数据，计算 VHDX 虚盘压缩回收余量、校验预算上限，并按安全层级输出只读演练清理计划。

## MCP Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `classify_disk_usage` | Classify directory snapshots into cache, build_artifact, logs_tmp, container_data, or protected_data categories. | 将目录体积快照分类为缓存、构建产物、日志临时、容器数据或受保护数据。 |
| `estimate_vhdx_compaction` | Compute reclaimable VHDX bloat comparing allocated virtual-disk GB, used GB, and post-cleanup GB. | 对比虚拟磁盘已分配体积、已用体积与清理后体积，估算 VHDX 可压缩空间。 |
| `build_cleanup_plan` | Build a prioritized, safety-tiered dry-run cleanup plan targeting a desired reclaim goal. | 按安全层级与释放空间优先级生成目标导向的只读演练清理计划。 |
| `check_disk_budget` | Compare current and projected disk footprints against quota thresholds and growth rates. | 对比当前及预测磁盘占用与配额阈值及增长速率。 |

## CLI Usage / 命令行用法

```bash
python -m src.wsl_disk_budget --list-tools

python -m src.wsl_disk_budget --tool classify_disk_usage --args '{"directories": [{"path": "/opt/app/node_modules", "size_gb": 3.5}, {"path": "/srv/data/db", "size_gb": 12.0}]}'

python -m src.wsl_disk_budget --tool estimate_vhdx_compaction --args '{"vhdx_allocated_gb": 80, "fs_used_gb": 42, "planned_reclaim_gb": 10}'

python -m src.wsl_disk_budget --tool build_cleanup_plan --args '{"directories": [{"path": "/tmp/cache", "size_gb": 2.5}, {"path": "/srv/app/node_modules", "size_gb": 4.0}], "target_reclaim_gb": 5.0}'

python -m src.wsl_disk_budget --tool check_disk_budget --args '{"used_gb": 45, "quota_gb": 60, "monthly_growth_gb": 5, "months": 4}'
```
