---
name: data-lake-skill
description: Bilingual lakehouse and data-lake table design skill for auditing Bronze/Silver/Gold zones, file sizing, compaction/Z-order, time-travel retention, PII governance, and cost checks.
---

# Lakehouse & Data-Lake Design Skill / 数据湖仓表设计评审技能包

## When to Use / 适用场景
- Designing Delta/Iceberg/Hudi tables across Bronze, Silver, and Gold medallion layers.
- Diagnosing small-file explosions, high snapshot storage bills, slow scans, or missing PII governance.
- 在数据湖仓建表、小文件治理、时间旅行保留策略与 PII 合规评审时使用。

## Workflow / 标准评审流程
1. **Audit Medallion Zones / 审计湖仓分层**: Call `audit_medallion_zones` to confirm immutable raw Bronze, deduplicated schema-enforced Silver, and curated Gold tables.
2. **Audit File Sizing & Compaction / 审计文件大小与合并**: Call `audit_file_sizing_compaction` to catch small-file problems (< 64MB avg), missing compaction schedules, and missing Z-order/clustering keys.
3. **Audit Retention & PII Governance / 审计保留期与 PII**: Call `audit_retention_and_pii` to validate time-travel retention, orphan-file vacuuming, PII masking/tagging, and erasure support.
4. **Estimate Storage Cost / 估算存储成本**: Call `estimate_storage_cost` across active data, snapshot/time-travel amplification, and cold archival tiers.
5. **Render Review Report / 输出评审报告**: Call `render_lakehouse_review` to generate a Markdown sign-off report (`READY`, `CONDITIONAL`, or `BLOCKED`).

## Review Rubric / 评审检查表
- [ ] **Clear medallion contracts**: Immutable Bronze, validated/deduplicated Silver, business-ready Gold.
- [ ] **Healthy file sizes**: Average data file 128–512MB with automated compaction and clustering/Z-order.
- [ ] **Bounded snapshots**: Time-travel retention <= 30d with periodic vacuuming of orphan files.
- [ ] **PII governed**: Columns tagged, masked/restricted in Gold, and deletion/erasure path verified.

## Example / 调用示例
```json
{
  "tool": "audit_file_sizing_compaction",
  "args": {
    "tables": [
      {
        "name": "silver.orders",
        "avg_file_mb": 256,
        "small_file_ratio_pct": 4.0,
        "compaction_scheduled": true,
        "clustering_keys": ["order_date", "tenant_id"]
      }
    ]
  }
}
```
