# ssh-bastion-map

**Multi-Hop Jump Host & Bastion Graph Planner / 多跳堡垒机拓扑与可达性规划器**

Pure Python 3.12 stdlib plugin that audits declarative bastion and jump-host reachability DAGs. Detects circular hop chains, unreachable internal targets, excessive hop depth, single-point-of-failure bastions, directly exposed non-bastion ports, and MFA/certificate hygiene flags. Exports safe `ProxyJump` config snippets and Mermaid topology diagrams. Performs zero network I/O.

纯 Python 3.12 标准库插件：审计声明式多跳堡垒机与跳板主机可达性拓扑，检测环路跳转、不可达目标、过深跳数、单点堡垒机故障、非堡垒机公网暴露与 MFA/证书策略缺失，并输出安全 `ProxyJump` 配置片段与 Mermaid 拓扑图。全程离线运行，不发起网络连接。

## Tools / 工具清单

| Tool | Description (EN / ZH) |
| --- | --- |
| `audit_bastion_graph` | Validate hop graph for cycles, unreachable hosts, SPOF bastions, exposed non-bastion nodes, and auth policy flags. / 校验跳转图中的环路、不可达主机、单点堡垒机、非堡垒机暴露与认证策略风险。 |
| `compute_jump_path` | Compute the shortest authenticated hop path from an entry point to a target host via BFS. / 使用 BFS 计算从入口到目标主机的最短合规跳转路径与冗余备选数。 |
| `emit_proxyjump_config` | Generate a clean OpenSSH-style `ProxyJump` client config snippet with zero hardcoded secret paths. / 生成干净的 OpenSSH 风格 `ProxyJump` 配置片段（不含任何私钥路径字面量）。 |
| `render_bastion_mermaid` | Export a Mermaid `flowchart LR` diagram showing entry bastions, jump tiers, and target nodes. / 导出 Mermaid `flowchart LR` 拓扑图，标注入口堡垒机、中继跳板与内部目标。 |

## CLI Usage / 命令行用法

```bash
python -m src.ssh_bastion_map --list-tools

python -m src.ssh_bastion_map --tool compute_jump_path --args '{"nodes":[{"id":"bastion","host":"bastion.example.test","role":"bastion","mfa":true,"can_reach":["jump-eu"]},{"id":"jump-eu","host":"jump-eu.example.test","role":"jump","mfa":true,"can_reach":["app-01"]},{"id":"app-01","host":"app-01.example.test","role":"target"}],"target":"app-01"}'
```

## Testing / 测试

```bash
python -m pytest -q
```
