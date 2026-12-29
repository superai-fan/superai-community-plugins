# SSH Certificate & CA Policy Auditor / SSH 证书与 CA 策略审计器

Pure-Python 3.12 stdlib offline SSH certificate metadata and Certificate Authority (CA) policy auditor.
纯 Python 3.12 标准库离线 SSH 证书元数据与 CA 签发策略审计插件。

- Homepage: <https://superai.fan/plugins/ssh-cert-ca-audit>
- License: MIT

## Features / 核心功能

- **Certificate Metadata Hygiene**: Audits key algorithm (`ed25519`, `ecdsa-sha2-nistp256+`, flags `dsa`/`sha1`), key bits, validity window (ephemeral <= 24h recommended), missing serial/key ID, and empty/wildcard principals.
  **证书元数据审计**：检查算法与密钥位数、短期有效期（建议 ≤ 24 小时）、序列号、主体列表与通配符风险。
- **Critical Options & Extensions**: Validates `source-address` CIDR restrictions, `force-command` scoping, and flags risky forwarding extensions (`permit-agent-forwarding`, `permit-port-forwarding`, `permit-X11-forwarding`).
  **关键选项与扩展审查**：核验来源地址约束与强制命令，识别代理/端口/X11 转发暴露风险。
- **CA Policy & Principal Matching**: Evaluates CA max-TTL/algorithm/principal policies and checks whether a certificate authorizes access to a target principal and source IP.
  **CA 策略与主体核验**：评估 CA 签发策略并离线模拟目标登录主体与来源 IP 授权。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `audit_ssh_certificate` | Audit a parsed SSH certificate metadata object against ephemeral-access best practices. |
| `audit_ca_policy` | Audit an SSH CA signing policy configuration object. |
| `check_principal_access` | Verify whether a cert authorizes `(principal, source_ip)` at a given time. |
| `score_cert_fleet` | Score a batch of SSH certificate metadata records and summarize violations. |
| `generate_ca_baseline` | Return a hardened SSH CA policy baseline for a tier (`bastion`/`prod`/`breakglass`). |

## CLI Usage / 命令行用法

```bash
python -m src.ssh_cert_ca_audit --list-tools
python -m src.ssh_cert_ca_audit --tool generate_ca_baseline --args '{"tier": "prod"}'
```

## Python API Example / Python 调用示例

```python
from src.ssh_cert_ca_audit import handle_tool

out = handle_tool("audit_ca_policy", {
    "policy": {"max_ttl_hours": 8, "allowed_algorithms": ["ssh-ed25519"], "require_source_address": True, "deny_root_principal": True}
})
print(out["ok"], out["result"]["verdict"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
