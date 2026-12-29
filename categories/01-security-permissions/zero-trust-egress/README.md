# Zero-Trust Egress Policy Auditor / 零信任出站策略审计器

Pure-Python 3.12 stdlib offline zero-trust outbound egress allowlist auditor and dry-run flow simulator.
纯 Python 3.12 标准库离线零信任出站白名单策略审计与模拟流量判决插件。

- Homepage: <https://superai.fan/plugins/zero-trust-egress>
- License: MIT

## Features / 核心功能

- **Policy Hygiene & Leak Detection**: Flags missing default-deny, wildcard `*` host or port allows, plain-text HTTP egress, metadata-endpoint exposure, and broad CIDR grants.
  **策略卫生与泄漏检测**：识别缺失默认拒绝、通配符放行、明文端口、元数据端点暴露与过宽网段授权。
- **Dry-Run Flow Evaluation**: Evaluates sample outbound flows (`host`, `ip`, `port`, `protocol`, `tls`) against ordered deny/allow rules with winning-rule traces.
  **模拟流量判决**：按 deny-first/优先级语义判定测试流是否放行并给出命中轨迹。
- **Policy Diff & Baseline Generator**: Compares before/after egress policies to surface newly opened destinations and emits hardened templates for `agent_sandbox`, `backend_api`, and `ci_runner`.
  **差异对比与基线模板**：对比策略修订并生成多场景零信任出站基线。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `audit_egress_policy` | Audit a zero-trust egress policy document for leaks and hygiene gaps. |
| `evaluate_egress_flow` | Simulate an outbound flow verdict against an egress policy. |
| `batch_dry_run` | Evaluate a list of sample outbound flows and summarize allow/deny stats. |
| `diff_egress_policies` | Compare before/after egress policy rules for newly widened access. |
| `generate_egress_baseline` | Generate a default-deny egress policy template for a workload profile. |

## CLI Usage / 命令行用法

```bash
python -m src.zero_trust_egress --list-tools
python -m src.zero_trust_egress --tool generate_egress_baseline --args '{"profile": "agent_sandbox"}'
```

## Python API Example / Python 调用示例

```python
from src.zero_trust_egress import handle_tool

base = handle_tool("generate_egress_baseline", {"profile": "agent_sandbox"})["result"]["policy"]
verdict = handle_tool("evaluate_egress_flow", {
    "policy": base,
    "flow": {"host": "api.example.com", "port": 443, "protocol": "tcp", "tls": True},
})
print(verdict["ok"], verdict["result"]["decision"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
