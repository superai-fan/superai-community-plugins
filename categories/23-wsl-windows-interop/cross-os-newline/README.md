# Repo Binary vs Text & EOL Policy Auditor (`cross-os-newline`)

仓库二进制与文本换行策略一致性审计器 — pure Python 3.12 stdlib MCP plugin for EOL and binary-vs-text hygiene across Windows and WSL.

## Overview / 简介

`cross-os-newline` inspects file-inventory text samples offline with zero filesystem mutations. It detects mixed LF/CRLF line endings, bare CR characters, missing trailing final newlines, UTF-8 BOM prefixes, binary-extension files mistakenly treated as text, and mismatches against declared EOL policy rules (`lf` for code/POSIX scripts, `crlf` for Windows batch scripts), then normalizes samples and builds remediation summaries.

本插件纯离线运行（零文件读写、零子进程），审计仓库文件样本中的 LF/CRLF 混合换行、孤立 CR、缺失末尾换行、UTF-8 BOM 前缀、二进制与文本策略错配，并支持文本归一化与修复汇总报告生成。

## MCP Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `audit_eol_samples` | Audit file content samples against cross-OS EOL, BOM, final-newline, and binary policy rules. | 按跨系统 EOL、BOM、末尾换行与二进制策略审计文件样本。 |
| `detect_binary_policy_mismatch` | Flag binary extensions marked as text or text files containing NUL bytes. | 标记被误判为文本的二进制扩展名或含 NUL 字节的文本文件。 |
| `normalize_eol_content` | Convert text content to target EOL (`lf` or `crlf`), strip UTF-8 BOM, and ensure a final newline. | 将文本转换为目标换行符（`lf` 或 `crlf`）、移除 UTF-8 BOM 并补全末尾换行。 |
| `summarize_repo_eol_health` | Aggregate per-extension EOL compliance statistics and remediation action counts. | 按扩展名聚合换行规范合规统计与修复项数量。 |

## CLI Usage / 命令行用法

```bash
python -m src.cross_os_newline --list-tools

python -m src.cross_os_newline --tool audit_eol_samples --args '{"files": [{"path": "run.sh", "content": "#!/bin/sh\r\necho hi\n"}]}'

python -m src.cross_os_newline --tool detect_binary_policy_mismatch --args '{"files": [{"path": "img.png", "declared_kind": "text"}]}'

python -m src.cross_os_newline --tool normalize_eol_content --args '{"content": "\ufeffa\r\nb", "target_eol": "lf"}'

python -m src.cross_os_newline --tool summarize_repo_eol_health --args '{"files": [{"path": "app.py", "content": "x = 1\n"}]}'
```
