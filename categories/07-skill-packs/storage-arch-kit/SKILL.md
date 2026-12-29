---
name: storage-arch-kit
description: Bilingual object, block, and DB storage architecture review skill for auditing tiering/lifecycle, durability/replication, hot-prefix skew, encryption, snapshots, and egress cost.
---

# Storage Architecture Review Kit / 对象/块/数据库存储架构评审技能包

## When to Use / 适用场景
- Designing object-storage buckets, block-volume mounts, or snapshot retention policies.
- Troubleshooting hot-prefix throttling, public-bucket exposure, missing lifecycle expiry, or unexpected egress bills.
- 在对象存储/块存储/快照架构评审、热点前缀排查、分层归档与出口成本预算时使用。

## Workflow / 标准评审流程
1. **Audit Lifecycle & Tiering / 审计分层生命周期**: Call `audit_lifecycle_tiering` to check hot->warm->archive transitions, incomplete-multipart cleanup, and retention ceilings.
2. **Audit Durability & Security / 审计持久性与安全**: Call `audit_durability_security` to verify public-access block, encryption at rest, versioning, cross-AZ/region replication, and object-lock/immutable snapshots.
3. **Audit Hot-Prefix Skew / 审计热点前缀倾斜**: Call `audit_prefix_skew` for sequential timestamp keys, hash-prefix distribution, and peak ops/sec per prefix.
4. **Estimate Storage & Egress Cost / 估算存储与出口成本**: Call `estimate_storage_egress_cost` across hot/warm/archive TB and monthly egress GB.
5. **Render Sign-Off Report / 输出评审报告**: Call `render_storage_review` to generate a Markdown review report (`READY`, `CONDITIONAL`, or `BLOCKED`).

## Review Rubric / 评审检查表
- [ ] **No public leaks**: Public bucket access blocked unless explicitly approved static distribution.
- [ ] **Encrypted & durable**: Encryption at rest, versioning, and multi-AZ/region replication enabled.
- [ ] **Automated lifecycles**: Warm/archive transitions plus abort-incomplete-multipart cleanup configured.
- [ ] **Even key prefixes**: Avoid raw monotonic prefixes on high-QPS object namespaces.

## Example / 调用示例
```json
{
  "tool": "estimate_storage_egress_cost",
  "args": {
    "hot_tb": 20,
    "warm_tb": 40,
    "archive_tb": 100,
    "egress_gb": 8000
  }
}
```
