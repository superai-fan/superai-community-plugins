# Cross-OS Build Artifact & Lock-Contention (`win-file-lock-qa`)

跨系统构建产物锁竞争与并行安全审计器 — pure Python 3.12 stdlib MCP plugin for parallel build write-conflict auditing across Windows and WSL.

## Overview / 简介

`win-file-lock-qa` analyzes declarative parallel build job graphs (`name`, `reads`, `writes`, `locks`, `depends_on`) offline with zero process execution. It detects write-write races (including Windows case-insensitive collisions and nested output directory overlaps), read-write races on unordered jobs, shared lockfile contention, and cross-FS `/mnt` locking risks, then partitions jobs into safe parallel execution waves.

本插件纯离线运行（零进程执行、零文件读写），分析并行构建任务的读写输出路径与锁依赖图，检测写-写竞态（含 Windows 大小写不敏感与目录嵌套重叠）、未排序读-写竞态、共享锁文件争用及 `/mnt` 跨系统锁风险，并将任务划分为安全的并行波次。

## MCP Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `audit_build_races` | Detect write-write, read-write, case-folding, and nested-directory races across parallel jobs. | 检测并行任务间的写-写、读-写、大小写折叠与嵌套目录竞态。 |
| `detect_lock_contention` | Identify shared lockfiles across concurrent jobs and flag `/mnt` DrvFs lock reliability hazards. | 识别并发任务共享的锁文件争用并标记 `/mnt` DrvFs 锁可靠性风险。 |
| `plan_safe_waves` | Partition jobs into conflict-free sequential waves maximizing safe parallelism. | 将任务划分为无写入/锁冲突的并行执行波次。 |
| `summarize_artifact_owners` | Build an inverted index mapping each output artifact path to its writing job(s). | 构建输出产物路径到写入任务的反向归属索引。 |

## CLI Usage / 命令行用法

```bash
python -m src.win_file_lock_qa --list-tools

python -m src.win_file_lock_qa --tool audit_build_races --args '{"jobs": [{"name": "a", "writes": ["dist/App.js"]}, {"name": "b", "writes": ["dist/app.js"]}]}'

python -m src.win_file_lock_qa --tool detect_lock_contention --args '{"jobs": [{"name": "a", "locks": ["/mnt/e/cache/build.lock"]}, {"name": "b", "locks": ["/mnt/e/cache/build.lock"]}]}'

python -m src.win_file_lock_qa --tool plan_safe_waves --args '{"jobs": [{"name": "a", "writes": ["dist/a"]}, {"name": "b", "writes": ["dist/a"]}, {"name": "c", "writes": ["dist/c"]}]}'

python -m src.win_file_lock_qa --tool summarize_artifact_owners --args '{"jobs": [{"name": "a", "writes": ["dist/bundle.js"]}]}'
```
