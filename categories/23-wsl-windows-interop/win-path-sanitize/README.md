# Cross-OS Filename & Path Sanitizer Kit (`win-path-sanitize`)

跨系统文件名与路径安全清洗套件 — pure Python 3.12 stdlib MCP plugin for portable filenames across Windows, Linux, and macOS.

## Overview / 简介

`win-path-sanitize` cleans single filenames, relative paths, and batch manifests so they remain valid and collision-free across Windows (NTFS), Linux (ext4), and macOS (APFS). It strips illegal characters, guards Windows reserved device names (`CON`, `NUL`, `PRN`, `AUX`, `COM1`-`COM9`, `LPT1`-`LPT9`), trims trailing dots and spaces, enforces NFC Unicode normalization, and truncates safely by UTF-8 byte length while preserving file extensions.

本插件纯离线运行（零文件系统写入、零子进程），面向 Windows、Linux 与 macOS 跨系统存储清洗文件名与路径，处理非法字符、保留设备名、末尾点或空格、NFC 归一化与保留扩展名的 UTF-8 字节长度截断，并支持批量去重映射。

## MCP Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `sanitize_filename` | Sanitize a single filename with NFC normalization, illegal char replacement, reserved-name guarding, and UTF-8 byte truncation. | 对单个文件名进行 NFC 归一化、非法字符替换、保留名保护及 UTF-8 字节上限截断。 |
| `sanitize_path` | Normalize and sanitize every segment of a relative path using forward slashes and optional `MAX_PATH` checking. | 使用正斜杠归一化并逐段清洗相对路径，支持 `MAX_PATH` 检查。 |
| `batch_sanitize_manifest` | Sanitize a batch of filenames/paths while resolving case-insensitive collisions deterministically. | 批量清洗文件名或路径，并确定性消解大小写冲突。 |
| `validate_portability` | Check whether a filename or path already satisfies Windows, Linux, and macOS storage constraints. | 检查文件名或路径是否已满足 Windows、Linux 与 macOS 跨系统存储约束。 |

## CLI Usage / 命令行用法

```bash
python -m src.win_path_sanitize --list-tools

python -m src.win_path_sanitize --tool sanitize_filename --args '{"filename": "CON:report*.pdf "}'

python -m src.win_path_sanitize --tool sanitize_path --args '{"path": "docs/bad:dir/NUL.txt"}'

python -m src.win_path_sanitize --tool batch_sanitize_manifest --args '{"names": ["Readme.md", "readme.md", "CON.txt"]}'

python -m src.win_path_sanitize --tool validate_portability --args '{"name": "safe-report_2026.pdf"}'
```
