# Cross-Shell Alias & Function Portability Kit (`shell-alias-port`)

跨终端别名与快捷函数移植转换器 — pure Python 3.12 stdlib MCP plugin for portable dev aliases across Bash, Zsh, Fish, and Nushell.

## Overview / 简介

`shell-alias-port` translates a single declarative alias and parameter-aware helper list into cleanly quoted configs for `bash`, `zsh`, `fish`, and `nu`. It also audits alias sets for invalid names, shell-builtin shadowing, duplicate definitions, and portability blockers (such as `&&` chaining or positional `$1` inside simple aliases), and parses existing Bash/Zsh alias lines into portable JSON specs.

本插件纯离线运行（零子进程、零网络请求），将统一的声明式开发别名与参数函数清单转换为 `bash`、`zsh`、`fish` 与 `nu` 规范配置，并审计非法名称、内置命令遮蔽、重复定义及不可移植语法，支持从 Bash/Zsh 文本解析回声明式清单。

## MCP Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `audit_aliases` | Audit declarative aliases for invalid names, builtin collisions, duplicates, quoting traps, and portability blockers. | 审计声明式别名中的非法名称、内置命令冲突、重复定义、引号陷阱与不可移植语法。 |
| `render_shell_aliases` | Translate alias specs into safely quoted `bash`, `zsh`, `fish`, or `nu` snippets. | 将别名配置转换为安全转义的 `bash`、`zsh`、`fish` 或 `nu` 片段。 |
| `parse_posix_aliases` | Parse existing Bash/Zsh `alias name='cmd'` lines into normalized declarative specs. | 将现有 Bash/Zsh `alias` 文本解析为规范化声明式清单。 |
| `diff_alias_sets` | Compare two alias sets for missing, extra, and command-drifted aliases across shells. | 对比两套跨终端别名清单中的缺失项、新增项与命令差异。 |

## CLI Usage / 命令行用法

```bash
python -m src.shell_alias_port --list-tools

python -m src.shell_alias_port --tool audit_aliases --args '{"aliases": [{"name": "gs", "command": "git status -sb"}]}'

python -m src.shell_alias_port --tool render_shell_aliases --args '{"aliases": [{"name": "gs", "command": "git status -sb"}], "target_shell": "fish"}'

python -m src.shell_alias_port --tool parse_posix_aliases --args '{"content": "alias gs='\''git status -sb'\''\nalias ll='\''ls -la'\''\n"}'

python -m src.shell_alias_port --tool diff_alias_sets --args '{"base": [{"name": "gs", "command": "git status"}], "target": [{"name": "gs", "command": "git status -sb"}]}'
```
