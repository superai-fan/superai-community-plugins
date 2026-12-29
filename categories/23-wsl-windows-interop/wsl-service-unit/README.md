# WSL Systemd & Background Service Linter (`wsl-service-unit`)

WSL Systemd 服务单元配置审计器 — pure Python 3.12 stdlib MCP plugin for WSL background service hygiene.

## Overview / 简介

`wsl-service-unit` parses INI-style systemd `.service` unit text offline without touching host daemons. It checks `[Unit]`, `[Service]`, and `[Install]` sections for missing `Description`, relative or `/mnt` `ExecStart` paths, invalid `Restart` policies, missing `RestartSec` or `MemoryMax` guards, CRLF endings, multi-unit `After=`/`Before=` ordering cycles, and generates clean hardened unit templates.

本插件纯离线运行（零系统调用、零守护进程修改），解析并审计 INI 风格 systemd `.service` 单元文本，检查缺失描述、相对或 `/mnt` `ExecStart` 路径、非法 `Restart` 策略、缺少 `RestartSec` 与 `MemoryMax` 保护、CRLF 换行以及多单元依赖环，并可生成规范化加固单元模板。

## MCP Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `audit_unit_file` | Parse and audit a single systemd `.service` unit text for structure, safety, restart, and resource limits. | 解析并审计单个 systemd `.service` 单元文件的结构、安全性、重启策略与资源上限。 |
| `detect_ordering_cycles` | Build `After=`/`Before=` dependency graph across multiple units and detect startup ordering cycles. | 基于多个单元的 `After=`/`Before=` 构建依赖图并检测启动顺序环。 |
| `score_hardening` | Score sandbox/hardening directives (`NoNewPrivileges`, `PrivateTmp`, `ProtectSystem`, `MemoryMax`, `User`). | 评估沙箱加固指令（`NoNewPrivileges`、`PrivateTmp`、`ProtectSystem`、`MemoryMax`、`User`）得分。 |
| `render_unit_template` | Emit a clean, LF-normalized, hardened systemd `.service` template from declarative fields. | 根据声明式参数输出干净的 LF 规范化加固 systemd `.service` 模板。 |

## CLI Usage / 命令行用法

```bash
python -m src.wsl_service_unit --list-tools

python -m src.wsl_service_unit --tool audit_unit_file --args '{"content": "[Unit]\nDescription=API Worker\n[Service]\nExecStart=/usr/bin/python3 /opt/app/main.py\nRestart=on-failure\nRestartSec=5\nMemoryMax=512M\n[Install]\nWantedBy=multi-user.target\n"}'

python -m src.wsl_service_unit --tool detect_ordering_cycles --args '{"units": [{"name": "a.service", "content": "[Unit]\nAfter=b.service\n"}, {"name": "b.service", "content": "[Unit]\nAfter=a.service\n"}]}'

python -m src.wsl_service_unit --tool score_hardening --args '{"content": "[Service]\nUser=app\nNoNewPrivileges=true\nPrivateTmp=true\nMemoryMax=256M\n"}'

python -m src.wsl_service_unit --tool render_unit_template --args '{"description": "Docs Server", "exec_start": "/usr/bin/python3 -m http.server 8000", "working_dir": "/srv/projects/docs", "user": "appuser", "memory_max": "256M"}'
```
