# Storage Architecture Review Kit / 对象/块/数据库存储架构评审技能包

Offline object, block, and database storage review skill built with pure Python 3.12 stdlib and zero network calls.

基于纯 Python 3.12 标准库的离线对象/块/数据库存储架构评审技能包，零网络调用，覆盖分层生命周期、持久性与副本安全、热点前缀倾斜与出口流量成本估算。

## Features / 核心特性
- **Lifecycle & tiering auditor**: Check hot->warm->archive rules, expiry TTLs, and incomplete multipart-upload cleanup.
- **Durability & security check**: Enforce public-access block, encryption at rest, versioning, multi-AZ/region durability, and snapshot policies.
- **Hot-prefix skew checker**: Catch monotonic timestamp key prefixes and high QPS per partition prefix.
- **Storage & egress cost estimator**: Model monthly hot/warm/archive TB and outbound egress GB.
- **Markdown sign-off report**: Combine all sections into a clear storage review artifact.

## Tools / 工具列表
| Tool | Description |
| --- | --- |
| `audit_lifecycle_tiering` | Audit lifecycle transitions, expiration rules, and multipart-upload cleanup. |
| `audit_durability_security` | Audit public-access blocks, encryption, versioning, replication, and snapshots. |
| `audit_prefix_skew` | Flag monotonic prefixes and excessive QPS per object key prefix. |
| `estimate_storage_egress_cost` | Estimate monthly storage and outbound egress costs across tiers. |
| `render_storage_review` | Render a Markdown storage architecture review report. |

## CLI Usage / 命令行用法
```text
python -m src.storage_arch_kit --list-tools
python -m src.storage_arch_kit --tool estimate_storage_egress_cost --args '{"hot_tb":10,"warm_tb":20,"archive_tb":50,"egress_gb":2000}'
```

## Python API / Python 调用示例
```python
from src.storage_arch_kit import handle_tool

res = handle_tool(
    "audit_durability_security",
    {"public_access_blocked": True, "encrypted_at_rest": True, "versioning_enabled": True, "multi_az_durable": True, "snapshots_automated": True},
)
print(res["result"]["status"])
```

## License / 许可证
MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
