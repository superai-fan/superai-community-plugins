# Cross-OS Mount & DrvFs Policy Auditor (`wsl-mount-auditor`)

跨系统挂载与 DrvFs 权限配置审计器 — pure Python 3.12 stdlib MCP plugin for WSL mount policy hygiene.

## Overview / 简介

`wsl-mount-auditor` parses and audits WSL `fstab` lines and declarative DrvFs mount option specs offline. It checks `metadata`, `umask`, `fmask`, `dmask`, `uid`/`gid`, `case=off|dir|force`, and `noatime` flags, catches overly permissive masks, duplicate mount targets, and invalid octal values, and renders clean `/etc/wsl.conf` and `/etc/fstab` templates.

本插件纯离线运行（零系统修改、零子进程），解析并审计 WSL `fstab` 与 DrvFs 挂载选项配置，校验 `metadata`、`umask`、`fmask`、`dmask`、`uid`/`gid`、`case=off|dir|force` 及 `noatime` 参数，识别过度宽松权限、重复挂载点与非法八进制掩码，并输出规范化配置模板。

## MCP Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `audit_mount_options` | Audit DrvFs option dicts/strings for `metadata`, octal masks, `case` mode, `noatime`, and security posture. | 审计 DrvFs 挂载选项中的 `metadata`、八进制掩码、`case` 模式、`noatime` 与安全性。 |
| `parse_fstab_text` | Parse multi-line `fstab` text, validate column counts, fstypes, duplicate mount points, and DrvFs flags. | 解析多行 `fstab` 文本，校验字段完整性、文件系统类型、重复挂载点与 DrvFs 参数。 |
| `simulate_effective_perms` | Compute effective POSIX file and directory mode bits after applying `umask`, `fmask`, and `dmask`. | 根据 `umask`、`fmask` 与 `dmask` 计算文件与目录的实际 POSIX 权限位。 |
| `render_mount_templates` | Emit clean declarative `[automount]` `wsl.conf` and `fstab` configuration templates. | 生成规范化的 `[automount]` `wsl.conf` 与 `fstab` 配置模板。 |

## CLI Usage / 命令行用法

```bash
python -m src.wsl_mount_auditor --list-tools

python -m src.wsl_mount_auditor --tool audit_mount_options --args '{"options": "metadata,umask=022,fmask=133,case=off,noatime"}'

python -m src.wsl_mount_auditor --tool parse_fstab_text --args '{"content": "e:/ /mnt/e drvfs metadata,umask=022,fmask=133,noatime 0 0\n"}'

python -m src.wsl_mount_auditor --tool simulate_effective_perms --args '{"umask": "022", "fmask": "111", "dmask": "022"}'

python -m src.wsl_mount_auditor --tool render_mount_templates --args '{"mounts": [{"drive": "e", "mount_point": "/mnt/e", "metadata": true, "umask": "022", "fmask": "111", "case": "off", "noatime": true}]}'
```

All Windows drive references use forward slashes (such as `e:/`).
