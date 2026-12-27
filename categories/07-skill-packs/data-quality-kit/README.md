# Data Quality & Pipeline SLA Design Kit / 数据质量与管道 SLA 设计技能包

Offline data-pipeline reliability and DQ SLA design skill built with pure Python 3.12 stdlib and zero network calls.

基于纯 Python 3.12 标准库的离线数据管道可靠性与数据质量 SLA 设计评审技能包，零网络调用，覆盖四大监控支柱（新鲜度/数据量/分布/Schema）、SLA 达标评估、回填契约及负责人告警路由。

## Features / 核心特性
- **4-pillar monitor audit**: Check freshness, volume, distribution, and schema coverage weighted by dataset tier (`tier0`, `tier1`, `tier2`).
- **DQ SLA evaluator**: Compare freshness lag, completeness %, uniqueness %, and recent schema breaks against target thresholds.
- **Backfill contract check**: Verify idempotency, partition scoping, dry-run staging, downstream notification, and rollback procedure.
- **Ownership & alert audit**: Ensure every dataset carries an owner, alert channel, runbook URL, and escalation SLA.
- **Markdown sign-off report**: Combine all sections into a clear pipeline reliability review report.

## Tools / 工具列表
| Tool | Description |
| --- | --- |
| `audit_dq_monitors` | Audit freshness, volume, distribution, and schema monitor coverage per dataset. |
| `evaluate_dq_sla` | Evaluate observed freshness, completeness, and uniqueness against SLA targets. |
| `audit_backfill_contract` | Verify idempotent, partition-scoped, and rollback-safe backfill design. |
| `audit_dq_ownership` | Audit dataset owner teams, routing channels, and runbook links. |
| `render_dq_review` | Render a Markdown data-quality & pipeline SLA design-review report. |

## CLI Usage / 命令行用法
```text
python -m src.data_quality_kit --list-tools
python -m src.data_quality_kit --tool audit_dq_monitors --args '{"datasets":[{"name":"dwh.orders","tier":"tier0","monitors":["freshness","volume","distribution","schema"]}]}'
```

## Python API / Python 调用示例
```python
from src.data_quality_kit import handle_tool

res = handle_tool(
    "evaluate_dq_sla",
    {"dataset": "dwh.orders", "freshness_lag_min": 25, "freshness_sla_min": 60, "completeness_pct": 99.8, "uniqueness_pct": 100.0},
)
print(res["result"]["status"])
```

## License / 许可证
MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
