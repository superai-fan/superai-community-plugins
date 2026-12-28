---
name: observability-kit
description: Bilingual OpenTelemetry, RED, and USE observability design-review skill for auditing metric cardinality traps, structured logs, trace sampling, alert routing, and runbook completeness.
---

# Observability Design-Review Kit / 可观测性设计评审技能包

## When to Use / 适用场景
- Before launching a new microservice, batch job, or platform component to production.
- During architecture reviews to validate telemetry cost, signal coverage, and on-call readiness.
- 在新服务上线前、架构评审阶段或告警风暴复盘后，系统化审查 Metrics、Logs、Traces 与告警路由设计。

## Workflow / 标准评审流程
1. **Inventory Telemetry Spec / 梳理遥测规范**: List metrics with labels and estimated label cardinalities, structured log fields, trace sampling settings, and paging alerts.
2. **Audit Metric Cardinality / 审计指标基数陷阱**: Call `audit_metric_cardinality` to catch unbounded labels (such as `user_id`, `trace_id`, `raw_path`, `email`) and estimate active time-series growth.
3. **Check RED/USE & Structured Logs / 检查 RED/USE 与结构化日志**: Call `audit_signal_coverage` to confirm service endpoints emit Rate, Errors, Duration (RED), infrastructure emits Utilization, Saturation, Errors (USE), and logs include correlation identifiers (`trace_id`, `span_id`, `service`, `level`, `timestamp`).
4. **Evaluate Trace Sampling / 评估链路采样策略**: Call `evaluate_trace_sampling` to verify head vs tail sampling, error retention, latency outlier capture, and projected span volume budget.
5. **Audit Alerts & Runbooks / 审计告警路由与手册**: Call `audit_alert_routing` to verify severity tiers, routing channels, deduplication windows, owner teams, and runbook URLs.
6. **Render Review Report / 输出评审报告**: Call `render_observability_report` to generate a Markdown sign-off report with gate status (`READY`, `CONDITIONAL`, or `BLOCKED`).

## Review Rubric / 评审检查表
- [ ] **No unbounded labels**: No metric label exceeds the series ceiling or embeds per-user/per-item identifiers.
- [ ] **RED & USE coverage**: Every service tier covers Rate/Errors/Duration and host/pool resources cover Utilization/Saturation/Errors.
- [ ] **Structured JSON logs**: Required correlation keys present; high-volume debug logs excluded from default production retention.
- [ ] **Tail or error-preserving sampling**: Errors and slow traces are captured reliably without exhausting span ingestion budgets.
- [ ] **Actionable paging alerts**: Every page-severity alert maps to an owner team, escalation channel, evaluation window, and valid runbook URL (`https://example.com/runbooks/...` or internal wiki).

## Example / 调用示例
```json
{
  "tool": "audit_metric_cardinality",
  "args": {
    "metrics": [
      {
        "name": "http_server_duration_ms",
        "type": "histogram",
        "labels": [
          {"name": "route", "distinct_values": 40},
          {"name": "status_class", "distinct_values": 5},
          {"name": "user_id", "distinct_values": 50000}
        ],
        "buckets": 10
      }
    ],
    "series_budget": 100000
  }
}
```
