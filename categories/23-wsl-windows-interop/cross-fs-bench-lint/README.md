# Cross-FS I/O & Symlink Compatibility Linter (`cross-fs-bench-lint`)

跨文件系统性能与符号链接体检器 — pure Python 3.12 stdlib MCP plugin for WSL / Windows filesystem compatibility.

## Overview / 简介

`cross-fs-bench-lint` audits file path lists and symlink inventories offline with zero filesystem mutations or shell calls. It identifies `/mnt/<drive>/` cross-FS I/O hotspots, case-insensitive name collisions, Windows reserved device names (`CON`, `NUL`, `PRN`, `AUX`, `COM1`-`COM9`, `LPT1`-`LPT9`), illegal characters, trailing dots or spaces, `MAX_PATH` (>260) violations, and unsafe symlink topologies, and generates deterministic rename remediation plans.

本插件纯离线运行（零文件写入、零子进程），用于体检跨文件系统路径列表与符号链接清单，识别 `/mnt/<drive>/` 性能热点、大小写冲突、Windows 保留设备名、非法字符、末尾点/空格、`MAX_PATH` 超长路径以及不安全符号链接拓扑，并生成确定性重命名修复建议。

## MCP Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `audit_paths` | Audit path lists for `/mnt` hotspots, case collisions, reserved names, illegal chars, trailing dots/spaces, and `MAX_PATH`. | 审计路径列表中的 `/mnt` 热点、大小写冲突、保留设备名、非法字符、末尾点/空格与 `MAX_PATH` 超长问题。 |
| `score_io_hotspots` | Classify paths by filesystem tier and estimate relative I/O penalty multipliers and migration priorities. | 按文件系统层级分类路径，评估相对 I/O 性能损耗倍率与迁移优先级。 |
| `audit_symlinks` | Detect cross-boundary symlinks, absolute POSIX links, root escapes, cycles, and broken targets. | 检测跨边界符号链接、绝对 POSIX 链接、越界相对链接、循环引用与失效目标。 |
| `suggest_rename_fixes` | Produce collision-free rename suggestions for reserved names, illegal chars, trailing dots/spaces, and case collisions. | 为保留设备名、非法字符、末尾点/空格及大小写冲突生成无冲突重命名建议。 |

## CLI Usage / 命令行用法

```bash
python -m src.cross_fs_bench_lint --list-tools

python -m src.cross_fs_bench_lint --tool audit_paths --args '{"paths": ["/mnt/e/workspace/app/node_modules/pkg/index.js", "/srv/projects/app/CON.txt", "/srv/projects/app/Readme.md", "/srv/projects/app/readme.md"]}'

python -m src.cross_fs_bench_lint --tool score_io_hotspots --args '{"paths": ["/mnt/e/workspace/app/node_modules/a.js", "/mnt/e/workspace/app/.git/index", "/srv/projects/api/main.py"]}'

python -m src.cross_fs_bench_lint --tool audit_symlinks --args '{"workspace_root": "/srv/projects/app", "symlinks": [{"path": "/srv/projects/app/link_out", "target": "/mnt/e/shared/data"}]}'

python -m src.cross_fs_bench_lint --tool suggest_rename_fixes --args '{"paths": ["/srv/projects/app/CON.txt", "/srv/projects/app/file.", "/srv/projects/app/App.md", "/srv/projects/app/app.md"]}'
```

Examples use forward slashes (such as `e:/workspace/app` and `/mnt/e/workspace/app`) for cross-platform safety; runtime parsing also handles backslashes dynamically.
