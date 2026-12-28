# Quick App Launcher / 跨系统应用快捷启动清单器

Pure Python 3.12 stdlib catalog manager for cross-OS Windows/WSL workspace shortcuts. Strictly allowlist-based validation with zero command execution.

纯 Python 3.12 标准库快捷启动清单管理插件，面向 Windows 与 WSL 工作区。仅执行基于白名单的静态校验与清单/搜索索引生成，绝不执行任何系统命令。

- Homepage: <https://superai.fan>
- Source: <https://github.com/superai-fan>
- License: MIT

## Tools / 工具列表

1. **`validate_catalog`**: Validate shortcut entries against allowed URI schemes and app aliases while blocking unsafe interpreters, metacharacters, and path traversal.
2. **`build_launcher_manifest`**: Generate a cross-OS launcher manifest with tokenized `argv` templates and a fuzzy search token index.
3. **`search_shortcuts`**: Rank validated shortcuts using exact, prefix, substring, token, and similarity matching with optional OS and tag filters.

## CLI Usage / 命令行用法

```bash
python src/quick_app_launcher.py --list-tools
python src/quick_app_launcher.py --tool validate_catalog --args '{"entries":[{"id":"docs","label":"Docs","kind":"uri","target":"https://superai.fan"}]}'
```
