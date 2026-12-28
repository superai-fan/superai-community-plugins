# Cross-OS Build & Watcher Bottleneck Audit (`win-wsl-perf-qa`)

跨系统构建与文件监听瓶颈诊断器 — pure Python 3.12 stdlib MCP plugin for WSL build and file-watcher performance diagnostics.

## Overview / 简介

`win-wsl-perf-qa` analyzes declarative build-path and file-count manifests offline with zero filesystem walks. It flags high-churn directories residing on `/mnt` DrvFs (`node_modules`, `.git`, `target`, `dist`, `build`, `__pycache__`, `.venv`, `vendor`), checks watcher counts against `max_user_watches` budgets, estimates build speedup factors when moving onto native ext4, and emits targeted watcher-ignore globs.

本插件纯离线运行（零目录遍历、零子进程），分析构建路径与文件计数清单，定位落在 `/mnt` DrvFs 上的高频变更目录，评估 `max_user_watches` 监听耗尽风险，测算迁移至原生 ext4 后的加速倍率，并生成精准的文件监听忽略建议。

## MCP Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `audit_build_manifest` | Analyze directory manifests (`path`, `file_count`, `churn_rate`) for `/mnt` build bottlenecks and I/O hotspots. | 分析构建目录清单（路径、文件数、变更频率）中的 `/mnt` 瓶颈与 I/O 热点。 |
| `check_inotify_budget` | Compare aggregate watched directories/files against `max_user_watches` limits and report headroom. | 对比监听目录/文件总数与 `max_user_watches` 上限并报告剩余余量。 |
| `estimate_migration_speedup` | Estimate relative build/watch speedup factors when moving cross-FS projects to native Linux ext4. | 测算将跨系统项目迁移至原生 Linux ext4 后的构建与监听相对加速比。 |
| `recommend_watcher_ignores` | Generate normalized ignore glob patterns covering detected high-churn cache and build directories. | 为检测到的高频缓存与构建目录生成规范化的监听忽略模式。 |

## CLI Usage / 命令行用法

```bash
python -m src.win_wsl_perf_qa --list-tools

python -m src.win_wsl_perf_qa --tool audit_build_manifest --args '{"entries": [{"path": "/mnt/e/app/node_modules", "file_count": 42000, "churn": "high"}]}'

python -m src.win_wsl_perf_qa --tool check_inotify_budget --args '{"entries": [{"path": "/srv/app/node_modules", "dir_count": 5000}], "max_user_watches": 8192}'

python -m src.win_wsl_perf_qa --tool estimate_migration_speedup --args '{"entries": [{"path": "/mnt/e/app/node_modules", "file_count": 30000, "build_seconds": 45}]}'

python -m src.win_wsl_perf_qa --tool recommend_watcher_ignores --args '{"entries": [{"path": "/mnt/e/app/node_modules", "file_count": 30000}]}'
```
