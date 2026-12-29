# WSL2 Container Compose & Volume Perf Audit (`wsl-docker-audit`)

WSL2 容器编排与挂载卷性能审计器 — pure Python 3.12 stdlib MCP plugin for WSL2 container Compose performance and hygiene.

## Overview / 简介

`wsl-docker-audit` audits declarative Compose service specs offline with zero container runtime calls. It detects slow `/mnt` or drive-prefixed bind mounts, missing `healthcheck` definitions, `user: root` or `privileged: true` settings, unbounded container logs (missing `max-size`/`max-file`), floating `:latest` images, missing restart policies, and host-port collisions, and generates optimized volume-migration hints.

本插件纯离线运行（零容器调用、零子进程），审计 WSL2 容器编排服务配置中的低效 `/mnt` 绑定挂载、缺失健康检查、`root` 与特权标志、未限额日志、`:latest` 浮动镜像、缺失重启策略以及宿主机端口冲突，并输出命名卷优化建议。

## MCP Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `audit_compose_spec` | Run a full performance, reliability, and security audit across declarative Compose services. | 对声明式 Compose 服务执行性能、可靠性与安全性全量审计。 |
| `audit_volume_mounts` | Classify volume mounts (named volume vs native ext4 vs `/mnt` DrvFs) and estimate I/O risk. | 分类挂载卷（命名卷、原生 ext4、`/mnt` DrvFs）并评估 I/O 性能风险。 |
| `detect_port_clashes` | Parse host-to-container port strings and detect host-port collisions and privileged ports. | 解析宿主机到容器的端口映射字符串，检测冲突与特权端口。 |
| `suggest_volume_optimizations` | Convert slow cross-OS bind mounts into named-volume migration suggestions. | 将低效跨系统绑定挂载转化为命名卷迁移优化建议。 |

## CLI Usage / 命令行用法

```bash
python -m src.wsl_docker_audit --list-tools

python -m src.wsl_docker_audit --tool audit_compose_spec --args '{"services": {"api": {"image": "python:3.12-slim", "ports": ["8000:8000"], "volumes": ["/mnt/e/app:/app"]}}}'

python -m src.wsl_docker_audit --tool audit_volume_mounts --args '{"services": {"db": {"volumes": ["pgdata:/var/lib/postgresql/data", "/mnt/e/data:/data"]}}}'

python -m src.wsl_docker_audit --tool detect_port_clashes --args '{"services": {"web": {"ports": ["8080:80"]}, "api": {"ports": ["8080:8000"]}}}'

python -m src.wsl_docker_audit --tool suggest_volume_optimizations --args '{"services": {"web": {"volumes": ["/mnt/e/proj/node_modules:/app/node_modules"]}}}'
```
