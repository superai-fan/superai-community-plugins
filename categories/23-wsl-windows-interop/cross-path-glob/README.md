# Cross-OS .gitignore & Glob Pattern Auditor (`cross-path-glob`)

跨系统忽略规则与 Glob 模式审计器 — pure Python 3.12 stdlib MCP plugin for WSL / Windows ignore-rule compatibility.

## Overview / 简介

`cross-path-glob` statically audits `.gitignore` and glob rule lists offline. It detects CRLF line endings, duplicate rules, case-sensitivity drift (`Build/` vs `build/`), shadowed negation rules (`!important.log` preceded by `logs/`), unescaped trailing spaces, backslash separators, Windows reserved device artifacts (`CON`, `NUL`, `PRN`, `AUX`, `COM1`-`COM9`, `LPT1`-`LPT9`), and evaluates which sample paths match under both case-sensitive (POSIX) and case-insensitive (Windows) semantics.

本插件纯离线运行（零文件读写、零子进程），静态审计 `.gitignore` 与 glob 规则集中的 CRLF 换行、重复规则、大小写冲突、被遮蔽的反选规则、末尾空格陷阱、反斜杠分隔符及 Windows 保留设备名，并支持模拟路径在 POSIX（区分大小写）与 Windows（不区分大小写）下的匹配差异。

## MCP Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `audit_gitignore` | Audit `.gitignore` text for CRLF, backslashes, trailing spaces, duplicates, case collisions, shadowed negations, and reserved names. | 审计 `.gitignore` 文本中的 CRLF、反斜杠、末尾空格、重复规则、大小写冲突、被遮蔽反选与保留名。 |
| `simulate_glob_match` | Evaluate sample paths against rules under both POSIX (case-sensitive) and Windows (case-insensitive) modes and report drift. | 在 POSIX（区分大小写）与 Windows（不区分大小写）双模式下模拟匹配路径并报告差异。 |
| `detect_shadowed_rules` | Identify exact duplicates, broad-directory shadows over later negations, and redundant subset globs. | 识别完全重复、目录规则遮蔽后续反选以及冗余子集规则。 |
| `normalize_gitignore` | Strip CRLF, convert backslash separators to `/`, deduplicate rules, and append optional cross-OS baseline entries. | 清理 CRLF、将反斜杠转为正斜杠、去重规则并可选补充跨系统基础忽略项。 |

## CLI Usage / 命令行用法

```bash
python -m src.cross_path_glob --list-tools

python -m src.cross_path_glob --tool audit_gitignore --args '{"content": "build/\nBuild/\n!build/keep.txt\n*.log \n"}'

python -m src.cross_path_glob --tool simulate_glob_match --args '{"rules": ["dist/", "*.tmp"], "paths": ["Dist/app.js", "src/cache.tmp", "src/main.py"]}'

python -m src.cross_path_glob --tool detect_shadowed_rules --args '{"rules": ["logs/", "!logs/audit.log", "*.pyc", "*.pyc"]}'

python -m src.cross_path_glob --tool normalize_gitignore --args '{"content": "node_modules/\r\nnode_modules/\r\n*.log\r\n"}'
```
