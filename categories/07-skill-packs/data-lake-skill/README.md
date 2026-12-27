# Lakehouse & Data-Lake Design Skill / 数据湖仓表设计评审技能包

Offline lakehouse and data-lake table design skill built with pure Python 3.12 stdlib and zero network calls.

基于纯 Python 3.12 标准库的离线数据湖仓表设计评审技能包，零网络调用，覆盖 Bronze/Silver/Gold 分层审计、小文件与合并治理、Z-Order 聚簇、时间旅行保留期、PII 治理及存储成本估算。

## Features / 核心特性
- **Medallion zone auditor**: Verify Bronze raw immutability, Silver deduplication and schema enforcement, and Gold ownership/contracts.
- **File sizing & compaction checker**: Detect small-file overhead (< 64MB), missing compaction jobs, and absent Z-order/clustering keys.
- **Retention & PII governance**: Check time-travel days, orphan cleanup, PII column tagging/masking, and erasure compliance.
- **Storage cost estimator**: Calculate monthly active, snapshot/time-travel, and cold-archive storage costs.
- **Markdown sign-off report**: Combine all sections into a clear lakehouse review artifact.

## Tools / 工具列表
| Tool | Description |
| --- | --- |
| `audit_medallion_zones` | Audit Bronze/Silver/Gold layer separation, schema enforcement, and immutability. |
| `audit_file_sizing_compaction` | Check average file MB, small-file ratio, compaction jobs, and clustering keys. |
| `audit_retention_and_pii` | Audit time-travel retention, vacuuming, PII tagging/masking, and deletion paths. |
| `estimate_storage_cost` | Estimate monthly lakehouse storage cost across active, snapshot, and archive tiers. |
| `render_lakehouse_review` | Render a Markdown lakehouse/data-lake table design review report. |

## CLI Usage / 命令行用法
```text
python -m src.data_lake_skill --list-tools
python -m src.data_lake_skill --tool estimate_storage_cost --args '{"active_tb":20,"snapshot_overhead_pct":25,"archive_tb":50}'
```

## Python API / Python 调用示例
```python
from src.data_lake_skill import handle_tool

res = handle_tool(
    "audit_file_sizing_compaction",
    {"tables": [{"name": "silver.events", "avg_file_mb": 192, "small_file_ratio_pct": 5, "compaction_scheduled": True, "clustering_keys": ["event_date"]}]},
)
print(res["result"]["status"])
```

## License / 许可证
MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
