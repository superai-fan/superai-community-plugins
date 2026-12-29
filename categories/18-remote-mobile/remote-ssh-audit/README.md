# remote-ssh-audit

**Remote Port, Tunnel & Bastion Policy QA** / **远程端口转发与跳板策略合规审计器**

Pure Python 3.12 stdlib plugin (`superai-remote-ssh-audit`, category `远程与移动端`, mode `local_bridge`) for auditing declarative remote port-forward tunnels and bastion hop graphs without accessing local keys, config directories, or the network.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `audit_tunnel_policy` | Check tunnel entries for wildcard binds, exposed admin ports, missing/expired TTL, MFA gaps, and `/0` sources. | 检查隧道策略中的通配监听、高危端口、过期时间、MFA 缺失与无限制源网段。 |
| `lint_bastion_routes` | Validate bastion hop graphs for cycles, excessive hop depth, direct public bypasses, and SPOF relays. | 校验跳板机路由图中的环路、超长跳数、公网直连绕行与单点故障节点。 |
| `check_port_conflicts` | Detect duplicate or wildcard-shadowed listener `(bind_host, bind_port, protocol)` conflicts. | 检测监听地址/端口/协议的重复冲突与通配遮蔽风险。 |
| `generate_hardening_plan` | Compile policy findings into a prioritized remediation plan and Markdown summary. | 将审计发现汇总为分优先级加固计划与 Markdown 报告。 |

## CLI Usage / 命令行用法

```bash
python -m src.remote_ssh_audit --list-tools
python -m src.remote_ssh_audit --tool audit_tunnel_policy --args '{"tunnels": [{"id": "t1", "bind_host": "localhost", "bind_port": 8443, "target_host": "api.example.test", "target_port": 443, "owner": "sre", "expires_at": "2027-01-15", "mfa_required": true, "allowed_sources": ["198.51.100.0/24"]}], "reference_date": "2026-12-26"}'
```

## Testing / 测试

```bash
python -m pytest -q
```
