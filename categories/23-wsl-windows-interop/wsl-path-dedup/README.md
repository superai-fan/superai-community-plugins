# Cross-OS Duplicate File & Hash Triage Kit (`wsl-path-dedup`)

跨系统重复文件哈希排查与清理规划器 — pure Python 3.12 stdlib MCP plugin for duplicate-file triage across host and WSL trees.

## Overview / 简介

`wsl-path-dedup` inspects file-size and SHA-256 inventory snapshots offline with zero filesystem mutations. It groups identical files across native WSL ext4 and `/mnt` DrvFs mounts, flags cross-FS duplicates (where hardlinks cannot be used), identifies same-filesystem hardlink candidates, computes wasted bytes, and produces deterministic dry-run retention plans preferring native Linux paths or shortest canonical paths.

本插件纯离线运行（零文件删除、零子进程），分析宿主机与 WSL 目录树的大小与 SHA-256 清单快照，聚合跨文件系统重复文件、识别同文件系统硬链接优化候选、计算浪费空间，并输出确定性只读保留与清理计划。

## MCP Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `find_duplicate_groups` | Group inventory entries by `(size_bytes, sha256)` and calculate wasted bytes and cross-FS overlap. | 按 `(size_bytes, sha256)` 聚合同哈希文件组，统计浪费字节与跨系统重叠情况。 |
| `identify_hardlink_candidates` | Separate duplicate groups into same-filesystem hardlink candidates vs cross-FS copy-only groups. | 将重复组区分为同文件系统硬链接候选与跨文件系统不可硬链接组。 |
| `build_retention_plan` | Choose one canonical keeper per duplicate group and emit a safe dry-run prune/hardlink plan. | 为每组重复文件选定保留副本，生成安全的只读演练清理或硬链接计划。 |
| `summarize_bloat_by_dir` | Aggregate wasted duplicate bytes by top-level directory prefix to spotlight storage hotspots. | 按顶层目录前缀聚合重复文件浪费空间，定位存储膨胀热点。 |

## CLI Usage / 命令行用法

```bash
python -m src.wsl_path_dedup --list-tools

python -m src.wsl_path_dedup --tool find_duplicate_groups --args '{"files": [{"path": "/srv/app/a.bin", "size_bytes": 1024, "sha256": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"}, {"path": "/mnt/e/app/a.bin", "size_bytes": 1024, "sha256": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"}]}'

python -m src.wsl_path_dedup --tool identify_hardlink_candidates --args '{"files": [{"path": "/srv/a/x.dat", "size_bytes": 2048, "sha256": "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"}, {"path": "/srv/b/x.dat", "size_bytes": 2048, "sha256": "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"}]}'

python -m src.wsl_path_dedup --tool build_retention_plan --args '{"files": [], "prefer_tier": "native_ext4"}'

python -m src.wsl_path_dedup --tool summarize_bloat_by_dir --args '{"files": [], "depth": 2}'
```
