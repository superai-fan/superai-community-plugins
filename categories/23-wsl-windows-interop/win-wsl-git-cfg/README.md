# win-wsl-git-cfg — Cross-OS Git Config Portability Auditor / 跨系统 Git 全局配置一致性与性能审计器

Clean-room, zero-dependency Python 3.12 MCP plugin that parses and audits declarative INI `gitconfig` snapshots across Windows and WSL environments for line-ending, filesystem-mode, symlink, long-path, and cache harmony.

无外部依赖的纯 Python 3.12 MCP 插件，用于解析并审计 Windows 与 WSL 环境中的声明式 INI `gitconfig` 快照，检查 `autocrlf`、`filemode`、`symlinks`、`longpaths`、`fscache`、`untrackedCache` 等跨系统一致性与性能配置。

## Tools / 工具列表

| Tool | Description (EN / ZH) |
|------|----------------------|
| `audit_gitconfig_snapshot` | Audit a single Windows or WSL INI gitconfig snapshot against portability and performance rules. / 对单份 Windows 或 WSL 的 INI gitconfig 快照执行可移植性与性能规则审计。 |
| `compare_win_wsl_gitconfigs` | Compare paired Windows and WSL gitconfig snapshots to catch conflicting `autocrlf`, `eol`, `filemode`, `symlinks`, or `ignorecase` settings. / 对比 Windows 与 WSL 双端 gitconfig 快照，识别换行符、权限位、符号链接与大小写配置冲突。 |
| `generate_recommended_gitconfig` | Generate a clean, minimal INI gitconfig recommendation for `windows`, `wsl_ext4`, or `wsl_drvfs` profiles. / 生成面向 `windows`、`wsl_ext4` 或 `wsl_drvfs` 场景的精简推荐 INI 配置片段。 |
| `parse_gitconfig_ini` | Parse raw gitconfig INI text into normalized lowercase `section.key` dictionary entries. / 将原始 gitconfig INI 文本解析为规范化的 `section.key` 字典。 |

## CLI Usage / 命令行用法

```bash
python -m src.win_wsl_git_cfg --list-tools

python -m src.win_wsl_git_cfg --tool audit_gitconfig_snapshot --args '{"ini_text":"[core]\n  autocrlf = true\n  longpaths = false\n","profile":"windows"}'

python -m src.win_wsl_git_cfg --tool compare_win_wsl_gitconfigs --args '{"win_ini":"[core]\n  autocrlf = true\n  filemode = false\n","wsl_ini":"[core]\n  autocrlf = input\n  filemode = true\n"}'

python -m src.win_wsl_git_cfg --tool generate_recommended_gitconfig --args '{"profile":"wsl_drvfs"}'

python -m src.win_wsl_git_cfg --tool parse_gitconfig_ini --args '{"ini_text":"[core]\n  symlinks = true\n  untrackedCache = true\n"}'
```
