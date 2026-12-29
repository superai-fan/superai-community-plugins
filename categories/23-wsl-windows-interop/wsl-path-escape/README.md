# wsl-path-escape — Cross-Shell Path Quoting & Argv Escaper / 跨终端路径引号转义与参数安全封装器

Clean-room, zero-dependency Python 3.12 MCP plugin for quoting and auditing filenames with spaces, unicode characters, leading dashes, and shell metacharacters across POSIX `shlex` and cross-OS JSON `argv` arrays.

无外部依赖的纯 Python 3.12 MCP 插件，用于对包含空格、Unicode 字符、前置短横线与 Shell 元字符的路径进行安全转义与审计，输出 POSIX `shlex` 安全引用与跨系统 JSON `argv` 数组。

## Tools / 工具列表

| Tool | Description (EN / ZH) |
|------|----------------------|
| `escape_path_posix` | Quote one or more paths safely with POSIX `shlex.quote`, optional `--` separator guard, and metacharacter risk notes. / 使用 POSIX `shlex.quote` 安全转义单个或多个路径并报告元字符风险。 |
| `build_safe_argv` | Build a validated cross-OS JSON `argv` array and equivalent POSIX command preview from a program and argument list. / 根据程序名与参数列表构建经过校验的跨系统 JSON `argv` 数组与 POSIX 命令预览。 |
| `audit_path_metachars` | Scan paths for spaces, quotes, globs, newlines, control chars, leading hyphens, and unicode hazards. / 扫描路径中的空格、引号、通配符、换行、控制字符、前置短横线与 Unicode 风险。 |
| `normalize_argv_paths` | Convert a JSON `argv` array's path arguments between POSIX `/mnt/<drive>/...` and normalized forward-slash Windows drive forms. / 在 POSIX `/mnt/<drive>/...` 与正斜杠 Windows 盘符路径之间转换 `argv` 数组中的路径参数。 |

## CLI Usage / 命令行用法

```bash
python -m src.wsl_path_escape --list-tools

python -m src.wsl_path_escape --tool escape_path_posix --args '{"paths":["/opt/my project/报告 (v1).md","-weird.txt"]}'

python -m src.wsl_path_escape --tool build_safe_argv --args '{"program":"python3","args":["-m","pytest","/opt/my app/tests"]}'

python -m src.wsl_path_escape --tool audit_path_metachars --args '{"paths":["/opt/ok.txt","/opt/a;b $(id).txt"]}'

python -m src.wsl_path_escape --tool normalize_argv_paths --args '{"argv":["rg","pattern","/mnt/e/workspace/app"],"target_os":"win_slash"}'
```
