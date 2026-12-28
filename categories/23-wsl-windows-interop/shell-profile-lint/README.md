# Cross-Shell RC & Startup Profiler Linter (`shell-profile-lint`)

跨终端启动脚本与配置体检器 — pure Python 3.12 stdlib MCP plugin for WSL / cross-shell startup hygiene.

## Overview / 简介

`shell-profile-lint` statically audits `.bashrc`, `.zshrc`, and POSIX profile text with zero execution. It detects CRLF line endings, slow initialization blocks (such as eager version managers and uncached completion scans), duplicate `PATH` appends, unquoted variable expansions, cross-OS `/mnt` sourcing, and command-substitution hotspots, then estimates startup latency and emits cleaned LF-normalized output with lazy-load advice.

本插件纯离线运行（零执行、零文件写入），静态审计 `.bashrc`、`.zshrc` 与 POSIX profile 文本，识别 CRLF 换行损坏、拖慢启动的初始化块、重复 `PATH` 追加、未加引号变量展开、`/mnt` 跨系统加载及命令替换热点，并估算启动耗时与生成 LF 规范化文本。

## MCP Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `audit_shell_profile` | Audit RC content for CRLF, duplicate `PATH` appends, unquoted expansions, `/mnt` sourcing, and syntax hygiene. | 审计 RC 脚本中的 CRLF、重复 `PATH` 追加、未加引号展开、`/mnt` 加载与语法卫生问题。 |
| `estimate_startup_cost` | Identify slow startup hooks (version managers, completions, prompt checks) and estimate shell startup delay in ms. | 识别拖慢启动的初始化钩子（版本管理器、补全扫描、提示符检测）并估算启动耗时（毫秒）。 |
| `detect_duplicate_exports` | Find repeated `export VAR=...`, `alias name=...`, and `PATH` directory entries across one or more RC files. | 在单个或多个 RC 文件中检测重复的 `export`、`alias` 与 `PATH` 目录项。 |
| `normalize_profile_text` | Strip CRLF endings, drop duplicate `PATH` lines, collapse redundant blank lines, and return a unified cleanup summary. | 清理 CRLF 换行、去除重复 `PATH` 追加行、压缩多余空行并返回清理摘要。 |

## CLI Usage / 命令行用法

```bash
python -m src.shell_profile_lint --list-tools

python -m src.shell_profile_lint --tool audit_shell_profile --args '{"content": "export PATH=${PATH}:/opt/bin\nexport PATH=${PATH}:/opt/bin\n", "shell_type": "bash"}'

python -m src.shell_profile_lint --tool estimate_startup_cost --args '{"content": "source $HOME/.nvm/nvm.sh\ncompinit\n"}'

python -m src.shell_profile_lint --tool detect_duplicate_exports --args '{"files": [{"name": ".bashrc", "content": "export FOO=1\nexport FOO=2\n"}]}'

python -m src.shell_profile_lint --tool normalize_profile_text --args '{"content": "export A=1\r\nexport PATH=${PATH}:/opt/bin\r\nexport PATH=${PATH}:/opt/bin\r\n"}'
```
