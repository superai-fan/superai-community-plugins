# Cross-OS Volume, Bind & Symlink Policy Map (`wsl-mount-matrix`)

跨系统卷挂载与符号链接策略矩阵器 — pure Python 3.12 stdlib MCP plugin for validating WSL/container mount policies.

## Overview / 简介

`wsl-mount-matrix` audits declarative volume, bind, and symlink mount tables offline with zero runtime calls. It detects duplicate or nested overlapping mount targets, slow `/mnt` or drive-prefixed bind mounts, writable mounts targeting sensitive runtime paths, missing `read_only` enforcement on reference mounts, and unsafe symlink-follow policies, and outputs a clean Markdown/JSON policy matrix.

本插件纯离线运行（零容器调用、零子进程），审计声明式卷、绑定与符号链接挂载表中的重复与嵌套重叠目标、低效 `/mnt` 绑定挂载、可写敏感路径、缺失只读保护及不安全符号链接跟随策略，并导出规范化 Markdown/JSON 策略矩阵。

## MCP Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `audit_mount_table` | Audit mount entries for overlapping targets, slow `/mnt` binds, writable sensitive dirs, and symlink risks. | 审计挂载表中的重叠目标、低效 `/mnt` 绑定、可写敏感目录与符号链接风险。 |
| `detect_target_overlaps` | Identify exact duplicate and nested parent/child mount target collisions. | 识别完全重复以及父子嵌套重叠的挂载目标冲突。 |
| `score_policy_posture` | Score read-only coverage, native-FS usage, and symlink containment across a mount table. | 评估挂载表的只读覆盖率、原生文件系统占比与符号链接收敛度得分。 |
| `render_policy_matrix` | Export a sorted policy matrix in `markdown` or `json` format. | 以 `markdown` 或 `json` 格式导出排序后的策略矩阵。 |

## CLI Usage / 命令行用法

```bash
python -m src.wsl_mount_matrix --list-tools

python -m src.wsl_mount_matrix --tool audit_mount_table --args '{"mounts": [{"source": "/srv/cfg", "target": "/etc/app", "mode": "ro", "type": "bind"}]}'

python -m src.wsl_mount_matrix --tool detect_target_overlaps --args '{"mounts": [{"target": "/app"}, {"target": "/app/data"}]}'

python -m src.wsl_mount_matrix --tool score_policy_posture --args '{"mounts": [{"source": "data_vol", "target": "/data", "mode": "rw", "type": "volume"}]}'

python -m src.wsl_mount_matrix --tool render_policy_matrix --args '{"mounts": [{"source": "/srv/cfg", "target": "/cfg", "mode": "ro", "type": "bind"}], "output_format": "markdown"}'
```
