# Multi-Region Architecture Review Kit / 多区域容灾架构评审技能包

Offline multi-region active-active and active-passive review skill built with pure Python 3.12 stdlib and zero network calls.

基于纯 Python 3.12 标准库的离线多区域容灾架构评审技能包，零网络调用，覆盖数据驻留合规、跨区复制延迟、仲裁防脑裂保护、DNS 故障切换与多区成本矩阵。

## Features / 核心特性
- **Data residency audit**: Verify datasets stay inside allowed jurisdictions including backup and DR targets.
- **Replication & quorum check**: Catch even-node split-brain traps, missing fencing tokens, conflict-policy gaps, and RPO breaches.
- **DNS failover auditor**: Evaluate TTL, health-check cadence, multi-region probes, and failover drill freshness.
- **Multi-region cost matrix**: Compare single-region baseline vs active-passive / warm-standby / active-active compute, storage, and egress costs.
- **Markdown sign-off report**: Combine all sections into an executive-ready review report.

## Tools / 工具列表
| Tool | Description |
| --- | --- |
| `audit_data_residency` | Verify dataset primary and replica regions comply with residency rules. |
| `evaluate_replication_quorum` | Check topology, witness/quorum symmetry, fencing, conflict policy, and lag vs RPO. |
| `audit_dns_failover` | Audit failover DNS TTL, health checks, probe independence, and drill recency. |
| `estimate_multiregion_cost` | Estimate monthly multi-region compute, storage, and cross-region egress uplift. |
| `render_multiregion_review` | Render a Markdown multi-region architecture review report. |

## CLI Usage / 命令行用法
```text
python -m src.multi_region_kit --list-tools
python -m src.multi_region_kit --tool estimate_multiregion_cost --args '{"base_monthly_compute":10000,"base_monthly_storage":2000,"topology":"active_passive","region_count":2,"replication_gb_per_month":5000}'
```

## Python API / Python 调用示例
```python
from src.multi_region_kit import handle_tool

res = handle_tool(
    "evaluate_replication_quorum",
    {"topology": "active_active", "region_count": 3, "replication_lag_sec": 3, "rpo_target_sec": 10, "fencing_enabled": True, "conflict_policy": "crdt"},
)
print(res["result"]["status"])
```

## License / 许可证
MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
