# cross-os-script-qa — Cross-OS Makefile/Package Script Linter / 跨平台构建脚本命令可移植性审计器

Clean-room, zero-dependency Python 3.12 MCP plugin for auditing declarative `scripts` maps (package manifests, task runners, build files) for POSIX-only idioms and quoting traps across Windows and WSL Linux.

无外部依赖的纯 Python 3.12 MCP 插件，用于审计声明式构建与包脚本映射表中的 POSIX 专属写法、单引号陷阱与分隔符问题，并提供跨平台可移植替代方案。

## Tools / 工具列表

| Tool | Description (EN / ZH) |
|------|----------------------|
| `audit_scripts_map` | Scan a `{name: command}` scripts dict for inline `VAR=1 cmd`, `rm -rf`, `export`, `cp/mv/mkdir -p`, single-quote traps, and drive backslashes. / 扫描脚本映射表中的内联环境变量、删除/复制命令、单引号陷阱与反斜杠路径。 |
| `audit_single_script` | Analyze one named command string and return matched rule findings plus portable rewrite hints. / 分析单条命名脚本命令并返回问题与可移植重写建议。 |
| `suggest_portable_rewrites` | Emit portable Python/task-runner rewrite suggestions for non-portable script entries. / 为不可移植的脚本条目生成跨平台 Python 替代写法建议。 |
| `explain_script_rules` | Return bilingual explanations for one or all script portability rules. / 返回指定或全部脚本可移植性规则的双语说明。 |

## CLI Usage / 命令行用法

```bash
python -m src.cross_os_script_qa --list-tools

python -m src.cross_os_script_qa --tool audit_scripts_map --args '{"scripts":{"build":"NODE_ENV=production vite build","clean":"rm -rf dist","test":"pytest -q"}}'

python -m src.cross_os_script_qa --tool audit_single_script --args '{"name":"dev","command":"export FOO=bar && python app.py"}'

python -m src.cross_os_script_qa --tool suggest_portable_rewrites --args '{"scripts":{"clean":"rm -rf build dist","prep":"mkdir -p out"}}'

python -m src.cross_os_script_qa --tool explain_script_rules --args '{"code":"INLINE_ENV_PREFIX"}'
```
