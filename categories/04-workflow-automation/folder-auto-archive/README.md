# Folder Auto Archive (`folder-auto-archive`)

[SuperAI Plugin Directory](https://superai.fan) · [GitHub](https://github.com/superai-fan)

## Overview / 简介

**EN:** Pure Python 3.12 standard-library directory organizer that matches files using extension, modification-age, byte-size, and regex rules. Supports dry-run planning, safe execution with path-traversal protection, conflict resolution, and SHA-256 verified rollback logs.

**中文：** 纯 Python 3.12 标准库目录自动归档器，按扩展名、修改时间、文件大小和正则表达式匹配规则，提供防越界演练计划、安全执行、冲突策略以及带 SHA-256 校验的回滚日志。

## Features / 核心特性

- Multi-criteria matching: `extensions`, `regex`, `min_size_bytes`, `max_size_bytes`, `min_age_days`, `max_age_days`
- Template destination paths with `{year}`, `{month}`, and `{ext}`
- Strict containment checks preventing path traversal outside `root_dir`
- Reversible rollback ledger with file integrity digests
- 多维规则匹配与 `{year}` / `{month}` / `{ext}` 目标目录模板
- 严格路径边界校验，杜绝目录穿越
- 支持 `rename`、`skip` 冲突策略与可逆回滚

## MCP / DSH / SuperAI Tools

| Tool | Description |
|------|-------------|
| `plan_archive` | Generate a dry-run move plan for a target directory using ordered rules. |
| `execute_archive` | Execute a plan (`dry_run=true` by default) and emit a rollback log. |
| `rollback_archive` | Revert file moves recorded in a rollback log. |

## CLI Usage / 命令行使用

```bash
python src/folder_auto_archive.py --list-tools
python src/folder_auto_archive.py --tool plan_archive --args '{"root_dir": "./inbox", "rules": [{"name": "docs", "extensions": [".pdf"], "target_subdir": "docs/{year}"}]}'
```

## Python API Example

```python
from folder_auto_archive import handle_tool

plan = handle_tool("plan_archive", {"root_dir": "./inbox", "rules": [{"name": "logs", "extensions": [".log"], "target_subdir": "logs/{month}"}]})
print(plan)
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
