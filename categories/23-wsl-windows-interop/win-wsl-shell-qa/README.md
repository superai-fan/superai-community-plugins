# win-wsl-shell-qa — Cross-OS Env Export & Shell Quote Linter / 跨系统环境变量导出与引号安全审计器

Clean-room, zero-dependency Python 3.12 MCP plugin for auditing declarative environment export specs across Windows (case-insensitive keys) and POSIX/WSL shells (strict identifier & quote rules).

无外部依赖的纯 Python 3.12 MCP 插件，用于审计跨 Windows（键名不区分大小写）与 POSIX/WSL（严格标识符与引用规则）的环境变量导出规范，并生成安全的导出片段。

## Tools / 工具列表

| Tool | Description (EN / ZH) |
|------|----------------------|
| `audit_env_exports` | Check a dict of env vars for invalid identifiers, Windows case collisions, spaces/metacharacters, newlines, and backslash paths. / 检查环境变量字典中的非法键名、Windows 大小写冲突、空格/元字符、换行与反斜杠路径。 |
| `render_safe_exports` | Render quote-safe POSIX `export KEY='value'` lines and JSON object payloads from a validated spec. / 生成安全单引号转义的 POSIX `export` 片段与 JSON 对象载荷。 |
| `lint_raw_export_lines` | Parse and lint raw `export KEY=value` lines for unquoted spaces, unquoted `$VAR`, duplicate keys, and missing `=`. / 解析并审计原始 `export KEY=value` 行中的未引用空格、未引用变量、重复键与语法错误。 |
| `diff_env_export_maps` | Compare two env export dicts reporting added, removed, and changed values plus key-case drift. / 对比两份环境变量导出表并输出新增、删除、变更及大小写漂移。 |

## CLI Usage / 命令行用法

```bash
python -m src.win_wsl_shell_qa --list-tools

python -m src.win_wsl_shell_qa --tool audit_env_exports --args '{"exports":{"APP_NAME":"my app","app_name":"dup","LOG_LEVEL":"info"}}'

python -m src.win_wsl_shell_qa --tool render_safe_exports --args '{"exports":{"GREETING":"it'\''s ready","MODE":"dev"}}'

python -m src.win_wsl_shell_qa --tool lint_raw_export_lines --args '{"lines":["export FOO=hello world","export BAR=$HOME"]}'

python -m src.win_wsl_shell_qa --tool diff_env_export_maps --args '{"base":{"A":"1"},"target":{"A":"2","B":"3"}}'
```
