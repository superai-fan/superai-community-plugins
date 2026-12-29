# wsl-path-env-map — Cross-OS Tool-Root & XDG Path Policy Map / 跨系统 XDG 目录与缓存路径策略映射器

Clean-room, zero-dependency Python 3.12 MCP plugin that maps logical `config`, `cache`, `data`, `state`, and `runtime` directories onto portable POSIX XDG and cross-OS forward-slash roots with collision and DrvFs policy audits.

无外部依赖的纯 Python 3.12 MCP 插件，用于将逻辑上的 `config`、`cache`、`data`、`state` 与 `runtime` 目录映射为可移植的 POSIX XDG 与跨系统正斜杠根目录，并审计目录冲突与 DrvFs 策略风险。

## Tools / 工具列表

| Tool | Description (EN / ZH) |
|------|----------------------|
| `resolve_xdg_layout` | Compute normalized `XDG_*` and per-app directory paths from a portable base root and app slug. / 基于可移植根目录与应用标识计算规范化 `XDG_*` 与应用子目录路径。 |
| `audit_dir_policy` | Audit a mapping of logical directory slots (`config`, `cache`, `data`, `state`, `runtime`) for overlaps, DrvFs caches, relative paths, and trailing slashes. / 审计逻辑目录映射表中的重叠冲突、DrvFs 缓存、相对路径与规范问题。 |
| `map_tool_roots` | Map multiple developer tools onto isolated sub-trees under a single clean tool root without cross-tool collisions. / 将多个开发工具映射到统一根目录下的隔离子树并确保无路径冲突。 |
| `export_xdg_env_snippet` | Render a quote-safe POSIX `export` snippet defining `XDG_*` and optional per-tool variables. / 生成包含 `XDG_*` 与可选工具路径变量的安全 POSIX `export` 片段。 |

## CLI Usage / 命令行用法

```bash
python -m src.wsl_path_env_map --list-tools

python -m src.wsl_path_env_map --tool resolve_xdg_layout --args '{"base_root":"/opt/xdg","app_name":"demo-cli","target":"posix"}'

python -m src.wsl_path_env_map --tool audit_dir_policy --args '{"dirs":{"config":"/opt/xdg/config","cache":"/mnt/e/cache","data":"/opt/xdg/data"}}'

python -m src.wsl_path_env_map --tool map_tool_roots --args '{"base_root":"/opt/tools","tools":["node","python","rust"]}'

python -m src.wsl_path_env_map --tool export_xdg_env_snippet --args '{"base_root":"/opt/xdg","app_name":"demo-cli"}'
```
