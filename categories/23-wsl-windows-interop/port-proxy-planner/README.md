# WSL-Host Port Forwarding & Conflict Planner (`port-proxy-planner`)

WSL 与宿主机端口映射规划器 — pure Python 3.12 stdlib MCP plugin for multi-distro WSL networking hygiene.

## Overview / 简介

`port-proxy-planner` audits multi-distro WSL-to-host port forwarding specs offline with zero system mutations. It detects exact and wildcard port collisions, guest-side overlaps, privileged port usage, ephemeral-range conflicts, dual-stack mismatches, and risky firewall exposure, allocates collision-free ports, and emits declarative JSON forwarding plans.

本插件纯离线运行（零网络调用、零系统命令），用于审计多发行版 WSL 与宿主机之间的端口映射冲突、特权端口、临时端口重叠、双栈不一致与防火墙暴露风险，支持自动分配空闲端口并输出声明式 JSON 规划方案。

## MCP Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `audit_port_mappings` | Validate port specs and detect exact, wildcard-overlap, guest, and ephemeral-range collisions across distros. | 校验端口映射规范并检测多发行版间的精确冲突、通配符重叠、容器侧冲突与临时端口重叠。 |
| `lint_firewall_exposure` | Audit privileged ports, wildcard bindings, sensitive service ports, IP classification, and dual-stack symmetry. | 审计特权端口、通配符监听、敏感服务端口、IP 分类以及双栈对称性。 |
| `allocate_free_ports` | Greedily assign conflict-free host ports for new service requests against existing mappings. | 在既有映射基础上为新服务请求分配无冲突的宿主机端口。 |
| `build_declarative_plan` | Emit a versioned declarative JSON forwarding plan with policy gates and rule identifiers. | 生成带版本元信息、策略门禁与规则编号的声明式 JSON 转发规划。 |

## CLI Usage / 命令行用法

```bash
python -m src.port_proxy_planner --list-tools

python -m src.port_proxy_planner --tool audit_port_mappings --args '{"mappings": [{"service": "api", "distro": "ubuntu", "protocol": "tcp", "host_ip": "198.51.100.10", "host_port": 8080, "guest_ip": "203.0.113.20", "guest_port": 8080}]}'

python -m src.port_proxy_planner --tool lint_firewall_exposure --args '{"mappings": [{"service": "db", "distro": "ubuntu", "protocol": "tcp", "host_ip": "localhost", "host_port": 5432, "guest_ip": "203.0.113.20", "guest_port": 5432}], "policy": "strict"}'

python -m src.port_proxy_planner --tool allocate_free_ports --args '{"existing": [{"service": "web", "distro": "ubuntu", "host_port": 8080}], "port_specs": [{"service": "docs", "distro": "debian", "preferred_port": 8080}]}'

python -m src.port_proxy_planner --tool build_declarative_plan --args '{"networking_mode": "mirrored", "policy": "strict", "mappings": [{"service": "web", "distro": "ubuntu", "protocol": "tcp", "host_ip": "localhost", "host_port": 8443, "guest_ip": "localhost", "guest_port": 8443}]}'
```

Examples use bare RFC 5737 documentation addresses (`198.51.100.10`, `203.0.113.20`) and `localhost`.
