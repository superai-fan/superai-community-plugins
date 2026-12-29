# Cross-OS Symlink & Junction Manifest QA (`win-wsl-symlink`)

跨系统符号链接与目录联接清单质检器 — pure Python 3.12 stdlib MCP plugin for symlink and junction manifest hygiene across Windows and WSL.

## Overview / 简介

`win-wsl-symlink` validates declarative symlink and Windows directory-junction manifests offline with zero filesystem mutations. It detects self-loops and multi-hop cycles, repo-boundary escapes via `..`, broken relative targets against an optional inventory, cross-OS `/mnt` boundary hops, duplicate link sources, backslash separators, and Windows junction-vs-file mismatches, and converts absolute links inside the repo into portable relative targets.

本插件纯离线运行（零文件系统修改、零子进程），校验符号链接与目录联接清单中的自环与多跳循环、相对路径越界、失效目标、跨 `/mnt` 边界跳转、重复源路径、反斜杠分隔符及联接类型不匹配问题，并支持将仓库内绝对链接转换为可移植相对链接。

## MCP Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `audit_link_manifest` | Audit symlink/junction entries for duplicates, escapes, cross-FS hops, junction-file mismatch, broken targets, and cycles. | 审计链接清单中的重复源、越界逃逸、跨系统跳转、联接类型错配、失效目标与循环引用。 |
| `detect_link_cycles` | Build directed link graph and detect self-loops and multi-hop cycles. | 构建有向链接图并检测自环与多跳循环依赖。 |
| `relativize_link_targets` | Convert absolute intra-workspace symlink targets into portable relative paths. | 将工作区内的绝对符号链接目标转换为可移植的相对路径。 |
| `export_link_summary` | Emit a clean forward-slash manifest summary in `json` or `markdown` format. | 以 `json` 或 `markdown` 格式输出规范化正斜杠链接摘要。 |

## CLI Usage / 命令行用法

```bash
python -m src.win_wsl_symlink --list-tools

python -m src.win_wsl_symlink --tool audit_link_manifest --args '{"workspace_root": "/srv/repo", "links": [{"source": "/srv/repo/bin/tool", "target": "../shared/tool", "kind": "symlink"}]}'

python -m src.win_wsl_symlink --tool detect_link_cycles --args '{"links": [{"source": "/srv/repo/a", "target": "/srv/repo/b"}, {"source": "/srv/repo/b", "target": "/srv/repo/a"}]}'

python -m src.win_wsl_symlink --tool relativize_link_targets --args '{"workspace_root": "/srv/repo", "links": [{"source": "/srv/repo/docs/guide", "target": "/srv/repo/shared/guide"}]}'

python -m src.win_wsl_symlink --tool export_link_summary --args '{"links": [{"source": "/srv/repo/a", "target": "./b", "kind": "symlink"}], "output_format": "markdown"}'
```
