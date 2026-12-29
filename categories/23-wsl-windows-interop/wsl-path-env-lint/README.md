# Cross-OS Script Shebang & Entrypoint Linter (`wsl-path-env-lint`)

跨系统脚本 Shebang 与入口点体检器 — pure Python 3.12 stdlib MCP plugin for portable script entrypoints across Windows and WSL.

## Overview / 简介

`wsl-path-env-lint` statically audits script entrypoints and wrapper launchers offline with zero execution. It detects UTF-8 BOM prefixes before `#!`, CRLF shebang line endings that cause kernel interpreter lookup failures in WSL, hardcoded absolute interpreter paths (recommending `/usr/bin/env`), missing executable mode flags, spaces in shebang arguments, and unquoted `$*` / `$@` forwarding inside wrapper scripts, and renders clean portable wrapper templates.

本插件纯离线运行（零执行、零子进程），静态审计脚本入口点与包装脚本中的 UTF-8 BOM 前缀、CRLF Shebang 换行损坏、硬编码解释器路径（推荐 `/usr/bin/env`）、缺失可执行权限标记、Shebang 多参数隐患及未加引号的参数透传，并生成可移植包装脚本模板。

## MCP Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `audit_entrypoint` | Audit a single script entrypoint for BOM, CRLF shebang, interpreter portability, exec bit, and wrapper quoting. | 审计单个脚本入口点的 BOM、CRLF Shebang、解释器可移植性、执行位与参数引用。 |
| `audit_entrypoint_batch` | Audit a batch of script entrypoint records and return aggregate readiness and failure summary. | 批量审计多个脚本入口点记录，返回整体就绪状态与失败汇总。 |
| `suggest_shebang` | Recommend a portable `/usr/bin/env` shebang line for a language or runtime name. | 为指定语言或运行时推荐可移植的 `/usr/bin/env` Shebang 行。 |
| `render_wrapper_script` | Generate a clean LF POSIX wrapper script with properly quoted `"$@"` argument forwarding. | 生成带安全 `"$@"` 参数透传的 LF POSIX 包装脚本模板。 |

## CLI Usage / 命令行用法

```bash
python -m src.wsl_path_env_lint --list-tools

python -m src.wsl_path_env_lint --tool audit_entrypoint --args '{"filename": "run.sh", "content": "#!/usr/bin/env bash\npython3 main.py \"$@\"\n", "mode": "0755"}'

python -m src.wsl_path_env_lint --tool audit_entrypoint_batch --args '{"entries": [{"filename": "a.py", "content": "#!/usr/bin/env python3\nprint(1)\n", "mode": "0755"}]}'

python -m src.wsl_path_env_lint --tool suggest_shebang --args '{"runtime": "python"}'

python -m src.wsl_path_env_lint --tool render_wrapper_script --args '{"target_command": "/opt/tools/cli", "runtime": "sh"}'
```
