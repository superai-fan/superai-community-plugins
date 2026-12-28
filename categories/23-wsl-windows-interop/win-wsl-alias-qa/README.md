# win-wsl-alias-qa — Shell Alias Collision & Shadowing Auditor / 终端别名冲突与内置命令遮蔽审计器

Clean-room, zero-dependency Python 3.12 MCP plugin that audits declarative shell alias maps and raw `alias name='cmd'` lines for circular loops, shadowed core utilities, duplicate definitions, unsafe flags, and DrvFs host targets.

无外部依赖的纯 Python 3.12 MCP 插件，用于审计声明式 Shell 别名映射与原始 `alias` 定义行，识别循环别名、核心内置命令遮蔽、重复定义、高危参数与 DrvFs 宿主机目标。

## Tools / 工具列表

| Tool | Description (EN / ZH) |
|------|----------------------|
| `audit_alias_map` | Audit a `{name: expansion}` alias dict for loops, shadowed core commands, risky flags, and cross-OS DrvFs calls. / 审计别名字典中的循环引用、核心命令遮蔽、高危参数与跨系统调用。 |
| `parse_alias_lines` | Parse raw `alias name='cmd'` text lines into structured definitions while detecting duplicate overrides. / 解析原始 `alias` 文本行并检测重复覆盖定义。 |
| `detect_alias_cycles` | Resolve multi-hop alias chains and flag self-wrappers or circular alias loops. / 解析多跳别名展开链并标记自包装或循环引用。 |
| `diff_alias_maps` | Compare baseline and updated shell alias maps reporting added, removed, and changed entries. / 对比两份别名映射表并输出新增、删除与变更条目。 |

## CLI Usage / 命令行用法

```bash
python -m src.win_wsl_alias_qa --list-tools

python -m src.win_wsl_alias_qa --tool audit_alias_map --args '{"aliases":{"ls":"ls --color=auto","a":"b","b":"a","gs":"git status"}}'

python -m src.win_wsl_alias_qa --tool parse_alias_lines --args '{"lines":["alias ll=\"ls -la\"","alias ll=\"ls -l\""]}'

python -m src.win_wsl_alias_qa --tool detect_alias_cycles --args '{"aliases":{"x":"y foo","y":"x bar"}}'

python -m src.win_wsl_alias_qa --tool diff_alias_maps --args '{"base":{"gs":"git status"},"target":{"gs":"git status -sb","ll":"ls -la"}}'
```
