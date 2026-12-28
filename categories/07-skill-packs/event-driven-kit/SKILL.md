---
name: event-driven-kit
description: Bilingual event-driven architecture review skill for auditing schema evolution, idempotency, DLQ design, ordering guarantees, backpressure, and consumer-lag readiness.
---

# Event-Driven Architecture Review Kit / 事件驱动架构评审技能包

## When to Use / 适用场景
- Reviewing new Kafka/Pulsar/SQS/EventBridge topics, producers, or async consumers before production launch.
- Hardening event pipelines after duplicate-processing incidents, poison-pill loops, or consumer lag spikes.
- 在异步消息链路设计评审、Schema 变更审查或积压与死信故障复盘时使用。

## Workflow / 标准评审流程
1. **Audit Event Schemas / 审计事件 Schema**: Call `audit_event_schemas` to verify CloudEvents-style envelope keys (`event_id`, `event_type`, `schema_version`, `occurred_at`, `source`), compatibility mode, and payload size bounds.
2. **Audit Consumer Resilience / 审计消费者韧性**: Call `audit_consumer_resilience` to check idempotency handling, dead-letter queue (DLQ) routing, bounded retry count, exponential backoff, and DLQ replay owner/alerts.
3. **Evaluate Ordering & Backpressure / 评估顺序与背压**: Call `evaluate_ordering_backpressure` to inspect partition keys, ordering guarantees, max concurrency/prefetch caps, backpressure mode, and consumer lag alert thresholds.
4. **Check Outbox & Replay / 核验发件箱与重放**: Call `check_outbox_and_replay` to confirm transactional outbox publishing, replay-safe side effects, topic retention windows, and offset checkpointing.
5. **Render EDA Review / 输出评审报告**: Call `render_eda_review` to emit a Markdown sign-off report with `READY`, `CONDITIONAL`, or `BLOCKED` status.

## Review Rubric / 评审检查表
- [ ] **Envelope & schema compatibility**: Standard metadata keys present and backward/full compatibility enforced in registry.
- [ ] **At-least-once safe**: Every consumer is idempotent using `event_id` or business deduplication key.
- [ ] **Bounded retries + DLQ**: Poison pills route to an alerted, owned DLQ after finite backoff retries.
- [ ] **Explicit ordering & lag SLA**: Partition keys match ordering domain; consumer lag threshold and autoscaling headroom documented.
- [ ] **Dual-write safe**: Producers emit domain events via transactional outbox or CDC rather than uncoordinated DB + broker writes.

## Example / 调用示例
```json
{
  "tool": "audit_consumer_resilience",
  "args": {
    "consumers": [
      {
        "name": "billing-invoice-worker",
        "idempotent": true,
        "dedup_key": "event_id",
        "dlq_configured": true,
        "dlq_owner": "billing-platform",
        "max_retries": 5,
        "exponential_backoff": true
      }
    ]
  }
}
```
