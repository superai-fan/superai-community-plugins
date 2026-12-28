# win-wsl-perm-qa — Cross-OS File Mode & DrvFs Metadata Auditor / 跨系统文件权限位与 DrvFs 元数据审计器

Clean-room, zero-dependency Python 3.12 MCP plugin for auditing octal file/directory mode manifests and WSL `[automount]` metadata options (`metadata`, `umask`, `fmask`, `dmask`).

无外部依赖的纯 Python 3.12 MCP 插件，用于审计八进制文件与目录权限清单及 WSL 自动挂载 `metadata`/`umask`/`fmask`/`dmask` 参数，预防过宽权限、敏感文件暴露与执行位丢失。

## Tools / 工具列表

| Tool | Description (EN / ZH) |
|------|----------------------|
| `compute_effective_modes` | Compute effective file and directory octal modes (`rwx`) from `umask`, `fmask`, and `dmask` options. / 根据 `umask`、`fmask` 与 `dmask` 计算文件和目录的实际生效八进制权限位。 |
| `audit_automount_options` | Audit WSL automount option strings (`metadata,umask=22,fmask=133,dmask=022`) for security and DrvFs mode parity. / 审计 WSL 自动挂载选项字符串中的安全性与元数据一致性。 |
| `audit_mode_manifest` | Audit a list of `{path, mode, type}` records for `0777`, world-writable bits, overly open sensitive configs, and missing script exec bits. / 审计文件与目录权限清单中的 `0777`、全局可写、敏感文件过宽及脚本执行位缺失。 |
| `recommend_automount_snippet` | Emit a hardened `[automount]` INI snippet enabling `metadata` with safe `umask`/`fmask`/`dmask` defaults. / 生成启用 `metadata` 与安全掩码默认值的 `[automount]` 配置片段。 |

## CLI Usage / 命令行用法

```bash
python -m src.win_wsl_perm_qa --list-tools

python -m src.win_wsl_perm_qa --tool compute_effective_modes --args '{"umask":"022","fmask":"133","dmask":"022"}'

python -m src.win_wsl_perm_qa --tool audit_automount_options --args '{"options":"umask=000,fmask=000"}'

python -m src.win_wsl_perm_qa --tool audit_mode_manifest --args '{"entries":[{"path":"bin/run.sh","mode":"0644"},{"path":"data/app.json","mode":"0777"}]}'

python -m src.win_wsl_perm_qa --tool recommend_automount_snippet --args '{"case_mode":"dir"}'
```
