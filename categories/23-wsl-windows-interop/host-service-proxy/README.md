# Cross-Boundary Local API & CORS Config Linter (`host-service-proxy`)

跨边界本地服务 CORS 与代理配置审计器 — pure Python 3.12 stdlib MCP plugin for WSL-host local reverse-proxy and CORS hygiene.

## Overview / 简介

`host-service-proxy` audits declarative local reverse-proxy route tables and CORS policies across WSL-host boundaries offline with zero network calls. It catches wildcard origin + credentials leaks, duplicate or shadowed route prefixes, missing upstream schemes, invalid ports, overly broad methods/headers, and unguarded path-rewrite mismatches, and simulates preflight CORS decisions plus clean JSON proxy config emission.

本插件纯离线运行（零网络请求、零子进程），审计 WSL 与宿主机边界的声明式本地反向代理路由与 CORS 策略，识别通配符 Origin 叠加 Credentials 泄漏、重复或被遮蔽的路由前缀、缺失上游协议、非法端口与过宽方法/请求头，并支持预检（Preflight）模拟与规范化 JSON 配置导出。

## MCP Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `audit_cors_policy` | Audit CORS policy dicts for wildcard origins with credentials, risky methods, missing origins, and max-age limits. | 审计 CORS 策略中的通配符来源叠加凭据、危险方法、缺失来源与 max-age 限制。 |
| `audit_proxy_routes` | Validate local reverse-proxy route prefixes, upstream targets, ports, duplicate prefixes, and shadowed ordering. | 校验本地反向代理路由前缀、上游地址、端口、重复前缀与遮蔽顺序。 |
| `simulate_cors_preflight` | Simulate an `OPTIONS` preflight check for an origin, method, and requested headers against a policy. | 按给定策略模拟特定来源、方法与请求头的 `OPTIONS` 预检决策。 |
| `render_proxy_manifest` | Compile clean routes and CORS policy into a normalized declarative JSON gateway manifest. | 将校验后的路由与 CORS 策略编译为规范化声明式 JSON 网关清单。 |

## CLI Usage / 命令行用法

```bash
python -m src.host_service_proxy --list-tools

python -m src.host_service_proxy --tool audit_cors_policy --args '{"policy": {"allowed_origins": ["http://localhost:3000"], "allowed_methods": ["GET", "POST"], "allow_credentials": true}}'

python -m src.host_service_proxy --tool audit_proxy_routes --args '{"routes": [{"prefix": "/api/v1", "upstream": "http://localhost:8000", "strip_prefix": true}]}'

python -m src.host_service_proxy --tool simulate_cors_preflight --args '{"policy": {"allowed_origins": ["http://localhost:3000"], "allowed_methods": ["GET", "POST"], "allowed_headers": ["Content-Type"]}, "origin": "http://localhost:3000", "method": "POST", "headers": ["Content-Type"]}'

python -m src.host_service_proxy --tool render_proxy_manifest --args '{"routes": [{"prefix": "/api", "upstream": "http://localhost:8000"}], "cors_policy": {"allowed_origins": ["http://localhost:3000"]}}'
```

All examples use `localhost` and `example.test`.
