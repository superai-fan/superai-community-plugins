# CIDR Subnet Planner / CIDR 子网与 VLSM 规划器

Pure-Python 3.12 stdlib IPv4/IPv6 subnetting, CIDR aggregation, overlap auditing, and VLSM allocation toolkit powered by `ipaddress` with zero network calls.
纯 Python 3.12 标准库 IPv4/IPv6 子网规划、CIDR 路由聚合、网段重叠检测与 VLSM 分配工具，基于内置 `ipaddress` 模块实现，零外部依赖、零联网调用。

- Homepage: <https://superai.fan>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Subnet Inspection**: Computes network address, broadcast address, netmask, hostmask, total addresses, usable host count, first/last usable host, and scope flags (private, global, loopback, link-local, documentation).
  **网段详情计算**：输出网络号、广播地址、掩码、通配掩码、可用主机数、起止可用地址及地址作用域。
- **Split & Summarize**: Splits a CIDR block into equal child subnets by new prefix length or subnet count, and aggregates/collapses contiguous IPv4 or IPv6 blocks into minimal CIDR supernets.
  **拆分与聚合**：按目标前缀或子网数量均分网段，或将连续网段聚合为最简路由前缀。
- **Overlap & Containment Checks**: Detects pairwise overlaps, duplicate prefixes, and containment relationships across mixed CIDR lists, plus checks whether an address belongs to any block.
  **重叠与包含检测**：批量排查网段重叠、冗余包含以及地址归属。
- **VLSM Allocation**: Packs named subnet requirements (by required usable hosts) largest-first inside a parent IPv4/IPv6 block, reporting remaining free CIDR blocks and utilization ratio.
  **VLSM 分配规划**：按所需主机数降序紧凑分配变长子网，输出剩余空闲网段与利用率。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `inspect_cidr` | Inspect network metadata, masks, usable host range, and scope flags for a CIDR block. |
| `split_subnet` | Split an IPv4/IPv6 CIDR block into equal child subnets by prefix or count. |
| `summarize_cidrs` | Collapse and summarize contiguous IPv4/IPv6 CIDR blocks into minimal supernets. |
| `check_overlaps` | Detect overlapping/duplicate/contained CIDR blocks and optional address membership. |
| `plan_vlsm` | Allocate variable-length subnets for named host requests inside a parent CIDR block. |

## CLI Usage / 命令行用法

```bash
python -m src.cidr_subnet_planner --list-tools
python -m src.cidr_subnet_planner --tool inspect_cidr --args '{"cidr": "<TEST_NET_CIDR>"}'
```

## Python API Example / Python 调用示例

```python
from src.cidr_subnet_planner import handle_tool

out = handle_tool("inspect_cidr", {"cidr": parent_cidr_block})
print(out["ok"], out["result"]["usable_hosts"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
