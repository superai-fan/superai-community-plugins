# Cross-OS Zip/Tar Archive Path Safety Auditor (`archive-path-lint`)

跨系统压缩包路径安全与编码审计器 — pure Python 3.12 stdlib MCP plugin for safe Zip/Tar extraction across Windows and WSL.

## Overview / 简介

`archive-path-lint` audits archive entry lists offline without extracting any files. It catches path traversal (`..` / Zip-Slip), absolute POSIX or drive-prefixed paths, backslash separators, Windows reserved device names (`CON`, `NUL`, `PRN`, `AUX`, `COM1`-`COM9`, `LPT1`-`LPT9`), illegal characters, trailing dots/spaces, case-insensitive collisions, missing UTF-8 flags / mojibake risk, and high compression expansion ratios (zip-bomb heuristics).

本插件纯离线运行（零解压写入、零子进程），审计压缩包条目清单中的路径穿越、绝对路径、反斜杠分隔符、Windows 保留设备名、非法字符、末尾点或空格、大小写冲突、非 UTF-8 文件名风险与异常膨胀率（压缩炸弹特征），并可生成安全归一化清单。

## MCP Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `audit_archive_entries` | Audit archive entries for traversal, absolute paths, reserved names, case collisions, illegal chars, and symlink hazards. | 审计压缩包条目的路径穿越、绝对路径、保留名、大小写冲突、非法字符与危险符号链接。 |
| `check_compression_ratios` | Check per-entry and aggregate compression ratios and uncompressed size ceilings to flag zip-bomb patterns. | 检查单条与整体压缩膨胀率及解压总大小上限，识别压缩炸弹风险。 |
| `audit_filename_encodings` | Inspect entries for non-ASCII paths missing the UTF-8 flag, replacement chars, control bytes, or NFC/NFD mismatch. | 检查缺少 UTF-8 标记的非 ASCII 路径、替换字符、控制字符与 NFC/NFD 归一化差异。 |
| `plan_safe_extraction` | Emit a safe normalized extraction plan stripping unsafe entries and resolving case/name collisions deterministically. | 生成安全的归一化解压映射计划，剔除危险条目并确定性消解命名冲突。 |

## CLI Usage / 命令行用法

```bash
python -m src.archive_path_lint --list-tools

python -m src.archive_path_lint --tool audit_archive_entries --args '{"entries": [{"name": "../evil.txt"}, {"name": "app/CON.txt"}, {"name": "app/Readme.md"}, {"name": "app/readme.md"}]}'

python -m src.archive_path_lint --tool check_compression_ratios --args '{"entries": [{"name": "big.bin", "compressed_bytes": 1000, "uncompressed_bytes": 500000}]}'

python -m src.archive_path_lint --tool audit_filename_encodings --args '{"entries": [{"name": "docs/报告.md", "utf8_flag": false}]}'

python -m src.archive_path_lint --tool plan_safe_extraction --args '{"entries": [{"name": "src/main.py"}, {"name": "../escape.sh"}]}'
```
