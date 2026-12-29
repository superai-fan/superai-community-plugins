# WSL2 DNS, Proxy & MTU Config Diagnostics (`wsl-net-diag-plan`)

WSL2 DNS 代理与 MTU 配置诊断规划器 — pure Python 3.12 stdlib MCP plugin for WSL2 network configuration hygiene.

## Overview / 简介

`wsl-net-diag-plan` audits declarative WSL2 `resolv.conf`, proxy environment mappings, and interface MTU values offline with zero network calls. It detects missing or duplicate nameservers, invalid IP syntax, `generateResolvConf` conflicts, CRLF endings, proxy-case drift, missing `NO_PROXY` bypass entries, and VPN-tunnel MTU fragmentation risks, then renders clean `wsl.conf` and `resolv.conf` templates.

本插件纯离线运行（零网络探测、零子进程），审计 WSL2 的 `resolv.conf`、代理环境变量与 MTU 参数配置，识别缺失或重复 nameserver、非法 IP、自动生成冲突、CRLF 换行、代理变量大小写漂移、缺少 `NO_PROXY` 绕过项以及 VPN 隧道 MTU 分片风险，并生成干净模板。

## MCP Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `audit_resolv_conf` | Parse and audit `resolv.conf` text for nameserver validity, duplicates, CRLF, search domains, and `ndots` options. | 解析并审计 `resolv.conf` 中的 nameserver 合法性、重复项、CRLF、search 域与 `ndots` 选项。 |
| `audit_proxy_config` | Check `HTTP_PROXY`/`HTTPS_PROXY`/`NO_PROXY` pairs for casing drift, missing scheme, and `localhost` bypass hygiene. | 检查代理环境变量的大小写一致性、协议头缺失与 `localhost` 绕过规则。 |
| `recommend_mtu` | Compute safe interface MTU accounting for encapsulation overhead (ethernet, vpn_tunnel, wireguard_like, pppoe, vxlan). | 按封装开销（以太网、VPN 隧道、PPPoE、VXLAN）推荐安全的 MTU 值并检测分片风险。 |
| `render_network_templates` | Generate clean LF `wsl.conf` `[network]` and `resolv.conf` templates using RFC 5737 documentation addresses. | 生成规范化 LF 的 `wsl.conf` `[network]` 与 `resolv.conf` 模板。 |

## CLI Usage / 命令行用法

```bash
python -m src.wsl_net_diag_plan --list-tools

python -m src.wsl_net_diag_plan --tool audit_resolv_conf --args '{"content": "nameserver 192.0.2.53\nnameserver 198.51.100.53\nsearch example.test\n"}'

python -m src.wsl_net_diag_plan --tool audit_proxy_config --args '{"env": {"HTTP_PROXY": "http://localhost:8080", "NO_PROXY": "localhost"}}'

python -m src.wsl_net_diag_plan --tool recommend_mtu --args '{"link_type": "vpn_tunnel", "configured_mtu": 1500}'

python -m src.wsl_net_diag_plan --tool render_network_templates --args '{"nameservers": ["192.0.2.53", "198.51.100.53"], "search_domains": ["example.test"]}'
```

All examples use bare RFC 5737 documentation addresses (`192.0.2.53`, `198.51.100.53`, `203.0.113.10`) or `localhost`.
