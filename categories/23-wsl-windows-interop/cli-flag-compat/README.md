# GNU vs BSD/Windows CLI Flag Portability Linter (`cli-flag-compat`)

跨平台脚本命令参数兼容性审计器 — pure Python 3.12 stdlib MCP plugin for portable shell scripts across WSL, Linux, macOS/BSD, and Git Bash.

## Overview / 简介

`cli-flag-compat` statically scans shell snippets offline for GNU-only command flags and bashisms (`sed -i`, `date -d`, `grep -P`, `readlink -f`, `xargs -r`, `stat -c`, `find -printf`, `tar --sort`, `cp --parents`, `[[ ... ]]`, and CRLF line endings). It scores portability per target OS (`posix`, `bsd_macos`, `git_bash`, `alpine_busybox`) and suggests clean POSIX-portable rewrites.

本插件纯离线运行（零执行、零子进程），静态检测 Shell 脚本中的 GNU 专属参数与 Bash 特性（`sed -i`、`date -d`、`grep -P`、`readlink -f`、`xargs -r`、`stat -c`、`find -printf`、`tar --sort`、`cp --parents`、`[[ ... ]]` 及 CRLF 换行），按目标平台评估可移植性得分并给出改写建议。

## MCP Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `audit_portability` | Scan shell script text for non-portable flags, bashisms, and CRLF issues against target platforms. | 扫描 Shell 脚本中的非可移植参数、Bash 特性与 CRLF 问题。 |
| `suggest_rewrites` | Return deterministic rewrite hints and replacement guidance for each flagged non-portable construct. | 为每个命中的非可移植写法提供确定性改写提示与替代方案。 |
| `matrix_compat_score` | Score a shell snippet across `posix`, `gnu_linux`, `bsd_macos`, `alpine_busybox`, and `git_bash`. | 评估脚本在五大目标环境下的可移植性矩阵得分。 |
| `lookup_flag_rule` | Look up portability details and portable alternatives for a specific command name (e.g. `sed`, `date`, `grep`). | 查询指定命令（如 `sed`、`date`、`grep`）的跨平台参数兼容规则与替代方案。 |

## CLI Usage / 命令行用法

```bash
python -m src.cli_flag_compat --list-tools

python -m src.cli_flag_compat --tool audit_portability --args '{"script": "sed -i s/a/b/ file.txt\ngrep -P \"\\d+\" app.log\n"}'

python -m src.cli_flag_compat --tool suggest_rewrites --args '{"script": "readlink -f ./app\nxargs -r rm\n"}'

python -m src.cli_flag_compat --tool matrix_compat_score --args '{"script": "date -d \"yesterday\" +%F\n"}'

python -m src.cli_flag_compat --tool lookup_flag_rule --args '{"command": "sed"}'
```
