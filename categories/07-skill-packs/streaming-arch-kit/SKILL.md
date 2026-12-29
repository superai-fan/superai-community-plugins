---
name: streaming-arch-kit
description: Bilingual event-streaming platform review skill for auditing partition keys, consumer groups, retention/compaction, schema registry, rebalancing, and lag alerts.
---

# Event-Streaming Platform Review Kit / 流式平台架构评审技能包

## When to Use / 适用场景
- Reviewing Kafka/Redpanda/Pulsar topics, broker durability configs, or consumer-group scaling plans.
- Diagnosing rebalance storms, hot partitions, unbounded storage bills, or missing schema compatibility checks.
- 在流式平台建 Topic、审查副本耐久性、排查消费组再均衡风暴与估算集群容量时使用。

## Workflow / 标准评审流程
1. **Audit Partitions & Consumer Groups / 审计分区与消费组**: Call `audit_partition_and_groups` to check partition sizing vs max consumers, replication factor (`>= 3`), `min_insync_replicas` (`>= 2`), and cooperative rebalancing.
2. **Audit Retention & Compaction / 审计保留与压缩**: Call `audit_retention_compaction` to validate `cleanup_policy`, retention days, tombstone retention for compacted topics, and message-size bounds.
3. **Audit Schema Registry & Lag Alerts / 审计 Schema 与积压告警**: Call `audit_registry_and_lag` to confirm schema registry enforcement, compatibility mode, lag alerting, and offset retention.
4. **Compute Stream Capacity / 测算存储与吞吐容量**: Call `compute_stream_capacity` from events/sec, average bytes, replication factor, and retention days.
5. **Render Sign-Off Report / 输出评审报告**: Call `render_streaming_review` to generate a Markdown review report (`READY`, `CONDITIONAL`, or `BLOCKED`).

## Review Rubric / 评审检查表
- [ ] **Durable topics**: `replication_factor >= 3`, `min_insync_replicas >= 2`, `unclean_leader_election=False`.
- [ ] **Cooperative rebalancing**: Cooperative/sticky assignor enabled with sensible session/poll timeouts.
- [ ] **Bounded storage**: Explicit retention window or log compaction with tombstones configured.
- [ ] **Schema & lag governed**: Registry enforces compatibility mode and consumer-lag alerts route to owners.

## Example / 调用示例
```json
{
  "tool": "compute_stream_capacity",
  "args": {
    "events_per_sec": 5000,
    "avg_event_bytes": 1024,
    "replication_factor": 3,
    "retention_days": 7
  }
}
```
