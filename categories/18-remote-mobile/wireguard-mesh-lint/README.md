# wireguard-mesh-lint

**Overlay Mesh Config Topology Auditor / 零信任组网拓扑与配置审计器**

Pure Python 3.12 stdlib plugin that audits declarative WireGuard-style overlay mesh peer topologies. Checks graph connectivity, single-point-of-failure relays, CIDR address/route overlaps, MTU/keepalive/allowed-route policy rules, and generates Mermaid topology diagrams. Performs zero network I/O and never executes shell commands.

纯 Python 3.12 标准库插件：审计声明式 WireGuard 风格零信任组网拓扑。支持节点连通性与单点故障检测、CIDR 地址与路由重叠检测、MTU/Keepalive/AllowedIPs 配置合规校验及 Mermaid 拓扑图导出。全程离线运行，不发起网络请求也不执行外部命令。

## Tools / 工具清单

| Tool | Description (EN / ZH) |
| --- | --- |
| `audit_mesh_topology` | Analyze peer graph connectivity, isolated nodes, hub SPOFs, symmetric peering, and duplicate key fingerprints. / 分析节点图连通性、孤立节点、单点枢纽、对称对等关系与重复公钥指纹。 |
| `detect_cidr_overlaps` | Detect exact duplicates, subnet containment, and overlapping `allowed_ips` or interface CIDRs across peers. / 检测节点间接口地址及 `allowed_ips` 路由前缀的重复、包含与重叠冲突。 |
| `lint_peer_configs` | Validate MTU bounds, keepalive settings, endpoint formatting, PSK flags, and overly broad route prefixes. / 校验 MTU 范围、Keepalive 心跳、端点格式、预共享密钥标记与过宽路由前缀。 |
| `render_mermaid_topology` | Export a Mermaid `flowchart LR` diagram showing hubs, leaf nodes, endpoints, and flagged overlap links. / 输出 Mermaid `flowchart LR` 拓扑图，标出枢纽、叶节点、端口与风险链路。 |

## CLI Usage / 命令行用法

```bash
python -m src.wireguard_mesh_lint --list-tools

python -m src.wireguard_mesh_lint --tool detect_cidr_overlaps --args '{"peers":[{"id":"hub-a","address":"198.51.100.1/24","allowed_ips":["198.51.100.0/24"]},{"id":"node-b","address":"198.51.100.2/24","allowed_ips":["198.51.100.128/25"]}]}'
```

## Testing / 测试

```bash
python -m pytest -q
```
