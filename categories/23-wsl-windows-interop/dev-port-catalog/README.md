# Local Dev Service Registry & Port Map (`dev-port-catalog`)

本地开发服务清单与端口目录器 — pure Python 3.12 stdlib MCP plugin for conflict-free `localhost` service catalogs across host and WSL distros.

## Overview / 简介

`dev-port-catalog` tracks multi-project development service ports across host and WSL environments using `localhost` URLs. It validates port registries for clashes, privileged/ephemeral warnings, and duplicate service names, assigns fresh non-colliding ports inside configurable project blocks, resolves service lookups, and exports clean Markdown tables and JSON registry manifests.

本插件纯离线运行（零网络调用、零系统改动），基于 `localhost` 统一管理多项目在宿主机与 WSL 发行版间的开发服务端口，检测端口冲突与命名重复，按项目区块自动分配空闲端口，并导出 Markdown 表格与 JSON 注册表。

## MCP Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `audit_catalog` | Validate service entries for port collisions, duplicate names, invalid ports, and privileged/ephemeral warnings. | 校验服务清单中的端口冲突、重复服务名、非法端口以及特权/临时端口告警。 |
| `reserve_service_ports` | Reserve non-colliding `localhost` ports for new services inside a chosen range block. | 在指定端口区间内为新服务预留无冲突的 `localhost` 端口。 |
| `lookup_service` | Query the catalog by service name, project, distro, tag, or port number. | 按服务名、项目、发行版、标签或端口号检索服务目录。 |
| `export_catalog` | Render the sorted catalog as a Markdown port table, JSON manifest, or key-value summary. | 将排序后的服务目录导出为 Markdown 表格、JSON 清单或键值摘要。 |

## CLI Usage / 命令行用法

```bash
python -m src.dev_port_catalog --list-tools

python -m src.dev_port_catalog --tool audit_catalog --args '{"services": [{"name": "api", "project": "shop", "distro": "ubuntu", "port": 3100}, {"name": "web", "project": "shop", "distro": "host", "port": 3000}]}'

python -m src.dev_port_catalog --tool reserve_service_ports --args '{"services": [{"name": "api", "project": "shop", "port": 3100}], "additions": [{"name": "worker-ui", "project": "shop", "preferred_port": 3100}], "range_start": 3100, "range_end": 3199}'

python -m src.dev_port_catalog --tool lookup_service --args '{"services": [{"name": "api", "project": "shop", "port": 3100}], "query": "shop"}'

python -m src.dev_port_catalog --tool export_catalog --args '{"services": [{"name": "api", "project": "shop", "distro": "ubuntu", "port": 3100}], "output_format": "markdown"}'
```

All generated URLs use `localhost`.
