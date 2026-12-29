# Cross-OS Project Root & Bookmark Registry (`wsl-path-alias`)

跨系统项目根目录与书签映射管理器 — pure Python 3.12 stdlib MCP plugin for portable project-root bookmarks across host and WSL.

## Overview / 简介

`wsl-path-alias` maintains a logical bookmark registry mapping short alias names to forward-slash host paths and WSL POSIX/DrvFs paths offline. It detects duplicate aliases, overlapping project roots, invalid names, and `/mnt` latency hints; resolves equivalent paths across OS boundaries; and emits safely quoted POSIX export and shell navigation helpers.

本插件纯离线运行（零文件系统修改、零子进程），维护逻辑项目别名与宿主机正斜杠路径及 WSL 路径的映射表，检测重复别名、重叠根目录、非法命名与 `/mnt` 性能提示，支持跨系统路径互解并导出安全转义的 POSIX 环境变量与导航辅助代码。

## MCP Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `audit_bookmarks` | Audit bookmark entries for invalid alias names, duplicates, nested root overlaps, and `/mnt` latency notes. | 审计书签条目中的非法名称、重复别名、嵌套根目录重叠与 `/mnt` 性能提示。 |
| `resolve_bookmark` | Resolve a logical alias (plus optional subpath) into host forward-slash and WSL path equivalents. | 将逻辑别名（及可选子路径）解析为宿主机正斜杠路径与 WSL 路径。 |
| `convert_path_pair` | Translate a host forward-slash drive path into `/mnt/<drive>/...` or vice versa. | 在宿主机正斜杠盘符路径与 `/mnt/<drive>/...` 路径间双向转换。 |
| `export_posix_bookmarks` | Emit safely single-quoted POSIX `export` variables and `cd` jump helper snippets. | 导出安全单引号转义的 POSIX `export` 变量与跳转辅助函数片段。 |

## CLI Usage / 命令行用法

```bash
python -m src.wsl_path_alias --list-tools

python -m src.wsl_path_alias --tool audit_bookmarks --args '{"bookmarks": [{"alias": "api", "host_path": "e:/workspace/api", "wsl_path": "/srv/projects/api"}]}'

python -m src.wsl_path_alias --tool resolve_bookmark --args '{"bookmarks": [{"alias": "api", "host_path": "e:/workspace/api"}], "alias": "api", "subpath": "src/main.py"}'

python -m src.wsl_path_alias --tool convert_path_pair --args '{"path": "e:/workspace/app"}'

python -m src.wsl_path_alias --tool export_posix_bookmarks --args '{"bookmarks": [{"alias": "api", "wsl_path": "/srv/projects/api"}]}'
```

All Windows paths use forward slashes (such as `e:/workspace/app`).
