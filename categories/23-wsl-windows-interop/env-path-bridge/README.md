# Cross-OS Env & PATH Hygiene Doctor (`env-path-bridge`)

跨系统环境变量与 PATH 体检器 — pure Python 3.12 stdlib MCP plugin for WSL / Windows interop.

## Overview / 简介

`env-path-bridge` parses Windows and POSIX `PATH` strings plus `WSLENV` (`/p`, `/l`, `/u`, `/w`) definitions offline with zero shell execution. It detects duplicate segments, empty or relative entries, overly long `PATH` strings, cross-OS `/mnt/<drive>/` pollution, invalid or contradictory `WSLENV` flags, and shadowed executables, then emits clean normalized export payloads.

本插件纯离线运行（零子进程、零网络请求），用于解析 Windows/POSIX `PATH` 与 `WSLENV` 规范，检测重复路径、相对路径、超长 `PATH`、跨系统挂载项污染、非法或冲突的 `WSLENV` 标志位以及被遮蔽的可执行文件，并生成干净的规范化导出文本。

## MCP Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `audit_path` | Parse and score a Windows or POSIX `PATH` for duplicates, empty/relative entries, quoting, whitespace, length, and `/mnt` interop entries. | 解析并评估 Windows 或 POSIX `PATH`，检测重复项、空项、相对路径、引号、空格、长度与 `/mnt` 跨系统项。 |
| `parse_wslenv` | Parse `WSLENV` `VAR/flags` specs, validate `/p`, `/l`, `/u`, `/w`, flag conflicts, duplicates, and risky variables. | 解析 `WSLENV` 变量与标志位，校验 `/p`、`/l`、`/u`、`/w`、冲突标志、重复定义与高风险变量。 |
| `detect_shadowed_binaries` | Given an ordered `PATH` and directory-to-binary inventory, identify winning executables and shadowing chains across OS boundaries. | 根据有序 `PATH` 与目录可执行文件清单，识别生效路径与跨系统遮蔽链。 |
| `generate_normalized_exports` | Produce deduplicated, filtered, normalized exports in `posix_sh`, `wslenv_spec`, `kv_manifest`, or `json` format. | 生成去重、过滤、规范化后的导出配置，支持 `posix_sh`、`wslenv_spec`、`kv_manifest`、`json`。 |

## CLI Usage / 命令行用法

```bash
python -m src.env_path_bridge --list-tools

python -m src.env_path_bridge --tool audit_path --args '{"path_value": "/usr/local/bin:/usr/bin:/mnt/e/tools/node:/usr/bin", "os_style": "posix"}'

python -m src.env_path_bridge --tool parse_wslenv --args '{"wslenv_value": "PROJECT_ROOT/p:TOOL_DIRS/l/w:SHARED_MODE/u"}'

python -m src.env_path_bridge --tool detect_shadowed_binaries --args '{"path_value": "/usr/local/bin:/mnt/e/tools/bin:/usr/bin", "inventory": {"/usr/local/bin": ["python3"], "/mnt/e/tools/bin": ["node", "python3"], "/usr/bin": ["node"]}}'

python -m src.env_path_bridge --tool generate_normalized_exports --args '{"posix_path": "/usr/local/bin:/usr/bin:/mnt/e/tools/bin:/usr/bin", "wslenv_value": "PROJECT_ROOT/p:PROJECT_ROOT/p", "drop_mnt_interop": true, "target_format": "posix_sh"}'
```

## Example Windows Paths / Windows 路径示例

Examples use forward slashes (such as `e:/workspace/app` or `e:/tools/bin`) for cross-platform readability; backslash-delimited inputs are also accepted and normalized dynamically at runtime.
