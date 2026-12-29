# wsl-path-env-sync — Cross-OS Env Key & WSLENV Sync Auditor / 跨系统环境变量键名与 WSLENV 同步审计器

Clean-room, zero-dependency Python 3.12 MCP plugin for auditing paired Windows/WSL environment variable manifests and `WSLENV` flag specifications (`/p`, `/l`, `/u`, `/w`).

无外部依赖的纯 Python 3.12 MCP 插件，用于审计 Windows 与 WSL 双端环境变量清单及 `WSLENV` 转换标志（`/p`、`/l`、`/u`、`/w`），识别缺失键、标志冲突、重复项与同步差异。

## Tools / 工具列表

| Tool | Description (EN / ZH) |
|------|----------------------|
| `parse_wslenv_spec` | Parse a colon-separated `WSLENV` string into structured entries with flags (`/p`, `/l`, `/u`, `/w`) and validation errors. / 解析冒号分隔的 `WSLENV` 字符串并输出标志位与校验错误。 |
| `audit_wslenv_sync` | Audit `WSLENV` alongside host/WSL env dictionaries for missing keys, path-flag mismatches, duplicates, and `/u`+`/w` conflicts. / 结合双端环境字典审计 `WSLENV` 中的缺失键、标志错配与冲突。 |
| `diff_host_wsl_envs` | Compare host and WSL environment maps reporting only-host, only-WSL, changed values, and case-drift keys. / 对比宿主机与 WSL 环境映射并报告独有键、变更值与大小写漂移。 |
| `build_wslenv_string` | Build a clean, deduplicated, validated `WSLENV` string from structured entry specs. / 从结构化条目清单构建去重且校验通过的 `WSLENV` 字符串。 |

## CLI Usage / 命令行用法

```bash
python -m src.wsl_path_env_sync --list-tools

python -m src.wsl_path_env_sync --tool parse_wslenv_spec --args '{"wslenv":"APP_ROOT/p:TOOL_PATHS/l:ONLY_WIN/w"}'

python -m src.wsl_path_env_sync --tool audit_wslenv_sync --args '{"wslenv":"APP_ROOT/p:APP_ROOT/p","host_env":{"APP_ROOT":"e:/app"},"wsl_env":{"APP_ROOT":"/mnt/e/app"}}'

python -m src.wsl_path_env_sync --tool diff_host_wsl_envs --args '{"host_env":{"MODE":"dev","HOST_ONLY":"1"},"wsl_env":{"MODE":"prod","WSL_ONLY":"2"}}'

python -m src.wsl_path_env_sync --tool build_wslenv_string --args '{"entries":[{"name":"APP_ROOT","flags":["p"]},{"name":"TOOL_DIRS","flags":["l","u"]}]}'
```
