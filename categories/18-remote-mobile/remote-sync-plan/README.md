# Remote Sync Plan / 带宽感知远程增量同步规划器

- **Plugin ID**: `superai-remote-sync-plan`
- **Category**: `远程与移动端`
- **Execution Mode**: `local_bridge`
- **Compatibility**: `superai`, `mcp`, `SuperAI`
- **Homepage**: [https://superai.fan/plugins/remote-sync-plan](https://superai.fan/plugins/remote-sync-plan)

## Overview / 概述

**Remote Sync Plan** is an offline, bandwidth-aware directory delta sync planner built on pure Python 3.12 stdlib. It diffs SHA-256 manifests with include/exclude globs, computes resumable transfer chunks and ETAs, emits a dry-run sync plan, and synthesizes a deterministic rollback manifest.

**带宽感知远程增量同步规划器**基于纯 Python 3.12 标准库，支持 SHA-256 清单差异比对、包含/排除 glob 过滤、断点续传分片与耗时估算、Dry-Run 计划输出与可验证回滚清单生成。

## Tools / 工具列表

| Tool Name | Purpose |
|---|---|
| `plan_delta_sync` | Diff source and target SHA-256 manifests into upload/update/resume/skip/delete actions with ETA. |
| `build_rollback_manifest` | Generate a deterministic rollback manifest to revert a planned sync using prior target hashes. |
| `estimate_resume_chunks` | Compute remaining chunk byte ranges, completion percentage, and ETA for a large file transfer. |
| `build_directory_manifest` | Safely hash regular files in a local directory (skipping hidden files and symlinks by default). |

## CLI Usage / 命令行用法

```bash
python src/remote_sync_plan.py --list-tools
python src/remote_sync_plan.py --tool estimate_resume_chunks --args '{"file_size_bytes":10485760,"chunk_size_kb":512,"completed_indices":[0,1,2],"bandwidth_kbps":2048}'
```

## License / 许可证

MIT License. Maintained by the [SuperAI Open-Source Community](https://github.com/superai-fan) ([https://superai.fan](https://superai.fan)).
