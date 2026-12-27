# DevContainer JSON & Cross-OS Mount Auditor (`dev-container-qa`)

DevContainer 配置与跨系统挂载审计器 — pure Python 3.12 stdlib MCP plugin for WSL/host devcontainer configuration quality.

## Overview / 简介

`dev-container-qa` audits `devcontainer.json` configs offline (supporting JSONC comments and trailing commas) with zero container runtime calls. It detects unpinned `:latest` or untagged base images, slow `/mnt` or drive-letter bind mounts, duplicate or privileged `forwardPorts`, `privileged: true` / root `remoteUser` risks, duplicate/unpinned `features`, and recommends faster native volume alternatives.

本插件纯离线运行（零容器调用、零子进程），支持带注释与尾逗号的 `devcontainer.json` 审计，检测未锁定 `:latest` 或无标签镜像、低效 `/mnt` 或盘符绑定挂载、重复或特权 `forwardPorts` 端口、特权模式与 `remoteUser=root` 风险以及 `features` 版本未锁定或冲突问题，并给出原生命名卷优化建议。

## MCP Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `audit_devcontainer` | Run full audit over `devcontainer.json` text or object (image pinning, mounts, ports, user, security flags, features). | 对 `devcontainer.json` 执行全面审计（镜像版本、挂载、端口、用户、安全选项与 Feature）。 |
| `audit_mounts` | Inspect `mounts` entries for slow `/mnt` or drive bind mounts and recommend native named volumes. | 检查 `mounts` 中的低效 `/mnt` 或盘符挂载并推荐原生命名卷。 |
| `audit_forward_ports` | Validate `forwardPorts` and `portsAttributes` for duplicates, invalid ranges, and privileged ports. | 校验 `forwardPorts` 与 `portsAttributes` 中的重复、非法范围与特权端口。 |
| `audit_features` | Inspect `features` references for unpinned versions, duplicate feature names, and conflicting options. | 检查 `features` 引用中的未锁定版本、重复 Feature 与冲突选项。 |

## CLI Usage / 命令行用法

```bash
python -m src.dev_container_qa --list-tools

python -m src.dev_container_qa --tool audit_devcontainer --args '{"config": {"name": "api", "image": "python:latest", "remoteUser": "root", "forwardPorts": [8000, 8000]}}'

python -m src.dev_container_qa --tool audit_mounts --args '{"mounts": ["source=/mnt/e/workspace/app,target=/workspaces/app,type=bind"]}'

python -m src.dev_container_qa --tool audit_forward_ports --args '{"forward_ports": [80, 3000, 3000]}'

python -m src.dev_container_qa --tool audit_features --args '{"features": {"registry.example.test/features/node:1": {}, "registry.example.test/features/python:latest": {}}}'
```
