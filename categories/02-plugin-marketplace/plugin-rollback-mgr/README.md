# Plugin Rollback Manager / 插件快照与回滚管理器

**ID:** `superai-plugin-rollback-mgr`  
**Category:** 插件市场与管理  
**Execution Mode:** `local_bridge`  
**Compat:** `superai`, `mcp`, `dsh`  
**License:** MIT

## Overview / 简介

Plugin Rollback Manager builds deterministic SHA-256 snapshot manifests for local plugin directories, verifies directory integrity against drift or tampering, plans safe upgrades with locked paths, and performs staged atomic rollbacks via `os.replace`.

插件快照与回滚管理器为本地插件目录生成确定性的 SHA-256 快照清单，校验目录完整性并检测漂移或篡改，支持带锁定路径的安全升级规划，并通过 `os.replace` 执行原子级回滚。

## Features / 核心特性

- **Deterministic snapshots / 确定性快照**: Computes per-file SHA-256 and size plus a combined `digest_root` over sorted POSIX relative paths.
- **Integrity verification / 完整性校验**: Classifies `missing`, `added`, `modified`, and `size_mismatches`, validating the root digest.
- **Upgrade planning / 升级规划**: Emits ordered `add`, `update`, `delete`, `keep`, and `blocked` operations honoring `locked_paths`.
- **Atomic rollback / 原子回滚**: Stages backup files into temporary sibling files, verifies digests before swap, supports `dry_run`, and rejects path traversal.

## Tool Specs / 工具接口 (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `create_snapshot` | Build a SHA-256 snapshot manifest for a plugin directory and optionally save it as JSON. |
| `verify_snapshot` | Verify a directory against a snapshot manifest and report drift details. |
| `plan_upgrade` | Diff a current snapshot against a target snapshot and produce an ordered upgrade plan. |
| `apply_rollback` | Atomically restore files from a backup directory using a snapshot manifest. |

## CLI Usage / 命令行用法

```text
python src/plugin_rollback_mgr.py --list-tools
python src/plugin_rollback_mgr.py --tool create_snapshot --args '{"target_dir":"./my-plugin","label":"v1.0.0"}'
python src/plugin_rollback_mgr.py --tool verify_snapshot --args '{"target_dir":"./my-plugin","snapshot":{}}'
```

## Python API Example / Python 调用示例

```python
from src.plugin_rollback_mgr import handle_tool

snap = handle_tool("create_snapshot", {"target_dir": "./my-plugin", "label": "pre-upgrade"})
assert snap["ok"] is True
check = handle_tool("verify_snapshot", {"target_dir": "./my-plugin", "snapshot": snap["result"]})
assert check["result"]["status"] == "intact"
```

## Links & License / 链接与许可证

- Portal: <https://superai.fan>
- Source: <https://github.com/superai-fan>
- License: MIT (`Copyright (c) 2026 SuperAI Open-Source Community`)
