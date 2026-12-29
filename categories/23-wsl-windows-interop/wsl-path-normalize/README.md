# Cross-OS Relative & Monorepo Path Linter (`wsl-path-normalize`)

跨平台相对路径与单仓路径规范检查器 — pure Python 3.12 stdlib MCP plugin for clean monorepo path hygiene across Windows, WSL, Linux, and macOS.

## Overview / 简介

`wsl-path-normalize` audits path fields in repository configs offline with zero filesystem mutations. It detects hardcoded absolute POSIX or drive-prefixed paths, mixed `/` and backslash separators, redundant `.`/`..` segments, duplicate slashes, repo-root escapes, and trailing separators, then normalizes them to canonical forward-slash monorepo-relative paths.

本插件纯离线运行（零文件系统写入、零子进程），审计单仓配置中的路径字段，检测硬编码绝对路径或盘符前缀、混合分隔符、冗余 `.`/`..` 片段、重复斜杠、越界逃逸与末尾斜杠，并统一规范化为正斜杠相对路径。

## MCP Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `audit_config_paths` | Audit a mapping of config key -> path string for portability leaks, mixed separators, and escapes. | 审计配置键到路径字符串的映射，识别绝对路径泄漏、混合分隔符与越界问题。 |
| `normalize_relative_path` | Normalize a single path to canonical forward-slash relative form with optional repo-root rebasing. | 将单个路径规范化为标准正斜杠相对路径，支持可选仓库根重基准。 |
| `check_monorepo_boundaries` | Verify package-level path references do not escape their declared package or repo root. | 校验子包路径引用是否越出子包或仓库根目录边界。 |
| `batch_normalize_paths` | Normalize a list of paths and return before/after pairs plus aggregate rewrite statistics. | 批量规范化路径列表并返回前后对照与改写统计。 |

## CLI Usage / 命令行用法

```bash
python -m src.wsl_path_normalize --list-tools

python -m src.wsl_path_normalize --tool audit_config_paths --args '{"paths": {"entry": "src//./main.py", "cache": "/mnt/e/cache"}}'

python -m src.wsl_path_normalize --tool normalize_relative_path --args '{"path": "packages/web/../shared/./index.ts"}'

python -m src.wsl_path_normalize --tool check_monorepo_boundaries --args '{"package_dir": "packages/api", "refs": ["src/app.py", "../../other/file.py"]}'

python -m src.wsl_path_normalize --tool batch_normalize_paths --args '{"paths": ["src//a.py", "docs/./guide.md"]}'
```
