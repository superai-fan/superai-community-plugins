# Kubernetes NetworkPolicy Simulator / Kubernetes 网络策略模拟器

Pure-Python 3.12 stdlib offline Kubernetes `NetworkPolicy` ingress/egress reachability simulator and auditor.
纯 Python 3.12 标准库离线 Kubernetes `NetworkPolicy` 入站/出站可达性模拟与微隔离审计插件。

- Homepage: <https://superai.fan/plugins/network-policy-k8s>
- License: MIT

## Features / 核心功能

- **Policy Hygiene & Isolation Audit**: Detects namespaces lacking default-deny ingress/egress, empty `{}` allow-all peers, missing `policyTypes`, and overly broad port lists.
  **隔离规范审计**：识别缺失默认拒绝的命名空间、空选择器全放行规则与缺失策略类型声明。
- **Pod-to-Pod Reachability Simulator**: Evaluates `(source_pod, dest_pod, port, protocol)` connectivity using authentic Kubernetes additive-policy semantics (both egress of source AND ingress of destination must allow).
  **Pod 间可达性模拟**：严格遵循 Kubernetes 双端叠加语义判定源出站与目的入站是否同时放行。
- **DNS Egress Breakage Detection**: Warns when pods are selected by an Egress policy that forgets UDP/TCP port 53 to cluster DNS.
  **DNS 出站阻断预警**：识别启用出站隔离后遗漏 UDP/TCP 53 端口导致的域名解析故障。
- **Default-Deny & Scoped Generators**: Emits ready-to-apply `default-deny-all` and least-privilege `NetworkPolicy` JSON specifications.
  **最小权限策略生成**：一键生成默认拒绝与精确标签选择器策略 JSON。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `audit_network_policies` | Audit Kubernetes `NetworkPolicy` objects for isolation and hygiene gaps. |
| `simulate_pod_traffic` | Simulate pod-to-pod traffic reachability across a list of `NetworkPolicy` objects. |
| `check_dns_egress` | Check whether egress-isolated pods still permit UDP/TCP 53 DNS resolution. |
| `generate_default_deny` | Generate a namespace `default-deny-all` NetworkPolicy spec. |
| `suggest_least_privilege_policy` | Generate a scoped allow policy between source and destination labels. |

## CLI Usage / 命令行用法

```bash
python -m src.network_policy_k8s --list-tools
python -m src.network_policy_k8s --tool generate_default_deny --args '{"namespace": "prod"}'
```

## Python API Example / Python 调用示例

```python
from src.network_policy_k8s import handle_tool

out = handle_tool("generate_default_deny", {"namespace": "payments"})
print(out["ok"], out["result"]["spec"]["policyTypes"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
