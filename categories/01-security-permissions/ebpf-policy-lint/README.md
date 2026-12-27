# eBPF / Cilium L3-L7 & Syscall Policy Linter / eBPF/Cilium 网络与系统调用策略审计器

Offline auditor and dry-run simulator for container/Cilium-style L3/L4/L7 network and syscall tracing policies. Flags overly broad selectors, wildcard HTTP paths/methods, wide port ranges, and dangerous syscall allowlists, and proposes narrowed least-privilege rules. Pure Python 3.12 stdlib, zero network calls.

用于容器与 Cilium 风格 L3/L4/L7 网络及系统调用策略的离线审计与演练模拟器：识别宽泛选择器、通配 HTTP 路径/方法、过大端口范围与高危系统调用放行，并生成最小权限收紧建议。纯 Python 3.12 标准库实现，零网络调用。

## Features / 核心功能

- **L3/L4/L7 Policy Audit**: Flag `toEntities: ["all"]`, wildcard CIDR prefixes, broad port ranges, missing L7 HTTP path/method restrictions, and `endpointSelector: {}`.
- **Dry-Run Verdict Simulator**: Simulate a candidate flow (source labels, dest entity/CIDR, port, proto, HTTP method/path) against loaded policies to return `allow`/`deny` with matched rule ID.
- **Syscall Policy Lint**: Flag high-risk syscall allowances (`ptrace`, `bpf`, `mount`, `kexec_load`, `init_module`, `setns`) and suggest audit-only overrides.
- **Least-Privilege Narrowing**: Convert observed flow traces into exact narrowed L3/L4/L7 allow rules.
- **Policy Coverage Score**: Compute composite posture score (0-100) across network and syscall rules.

## Tools / 工具列表

| Tool | Description (EN / ZH) |
| --- | --- |
| `audit_network_policies` | Audit Cilium-style L3/L4/L7 policy dicts for wildcards / 审计 L3/L4/L7 网络策略风险 |
| `simulate_flow_verdict` | Dry-run simulate a flow against loaded policies / 演练模拟流量命中与放行裁决 |
| `audit_syscall_policy` | Audit eBPF syscall policy rules for risky syscalls / 审计系统调用策略高危放行项 |
| `narrow_policy_from_flows` | Synthesize minimal allow rules from observed flows / 基于观测流量收敛最小权限策略 |
| `score_policy_bundle` | Compute 0-100 score across network and syscall rules / 计算策略包综合安全评分 |

## CLI Usage / 命令行用法

```bash
python -m src.ebpf_policy_lint --list-tools
python -m src.ebpf_policy_lint --tool audit_syscall_policy --args '{"rules":[{"name":"r1","syscalls":["ptrace","read"],"action":"allow"}]}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

res = handle_tool(
    "audit_network_policies",
    {
        "policies": [
            {"name": "open-egress", "endpoint_selector": {}, "egress": [{"to_entities": ["all"]}]}
        ]
    },
)
print(res["ok"], res["result"]["compliant"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
