# Win-WSL Path Bridge / Win-WSL 路径桥接器

Pure Python 3.12 stdlib plugin for bidirectional path translation between Windows drive paths, WSL `/mnt/<drive>/...` paths, and WSL UNC paths (`wsl$` / `wsl.localhost`), with shell-escape helpers, batch translation, and interop linting.

纯 Python 3.12 标准库插件，用于在 Windows 盘符路径、WSL `/mnt/<drive>/...` 路径与 WSL UNC 路径之间进行双向转换，并提供 Shell 安全转义、批量转换以及跨系统文件名与大小写冲突检查。

- Homepage: <https://superai.fan>
- Source: <https://github.com/superai-fan>
- License: MIT

## Tools / 工具列表

1. **`convert_path`**: Convert a single path between `windows`, `wsl`, `unc_wsl_dollar`, and `unc_wsl_localhost`, with optional `posix` or `win_quote` escaping.
2. **`batch_convert_paths`**: Translate a list of paths in one call with per-item diagnostics and summary counters.
3. **`lint_paths`**: Detect reserved Windows device names, illegal filename characters, trailing spaces/dots, overly long paths, and sibling case collisions.

## CLI Usage / 命令行用法

```bash
python src/win_wsl_path_bridge.py --list-tools
python src/win_wsl_path_bridge.py --tool convert_path --args '{"path":"/mnt/e/projects/app","target":"windows"}'
```

## Example Formats / 路径格式示例

- Windows: `<drive>:/projects/app`
- WSL mount: `/mnt/<drive>/projects/app`
- UNC (`wsl.localhost`): `//wsl.localhost/Ubuntu/work/app`
- UNC (`wsl$`): `//wsl$/Ubuntu/work/app`
