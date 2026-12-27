---
name: data-quality-kit
description: Bilingual data-pipeline reliability and DQ SLA design skill for validating freshness, volume, distribution, and schema monitors, backfill contracts, ownership, and alert routing.
---

# Data Quality & Pipeline SLA Design Kit / 数据质量与管道 SLA 设计技能包

## When to Use / 适用场景
- Onboarding critical warehouse tables, feature stores, or BI marts into production SLA tiers.
- Conducting reliability reviews after silent stale-data incidents, schema breaks, or painful backfills.
- 在核心数仓表、特征库或报表宽表上线前评审数据质量监控、回填契约与告警归属。

## Workflow / 标准评审流程
1. **Audit DQ Monitors / 审计四大监控支柱**: Call `audit_dq_monitors` to verify every dataset covers `freshness`, `volume`, `distribution`, and `schema` checks.
2. **Evaluate DQ SLAs / 评估数据质量 SLA**: Call `evaluate_dq_sla` to compare observed freshness lag, completeness, uniqueness, and schema-break counts against SLA targets.
3. **Audit Backfill Contracts / 审计回填契约**: Call `audit_backfill_contract` to verify idempotent partition overwrites, staging dry-runs, downstream notifications, and rollback readiness.
4. **Audit Ownership & Alerting / 审计归属与告警**: Call `audit_dq_ownership` to confirm named owner teams, routing channels, escalation tiers, and runbook links.
5. **Render DQ Review Report / 输出评审报告**: Call `render_dq_review` to emit a Markdown sign-off report with `READY`, `CONDITIONAL`, or `BLOCKED` status.

## Review Rubric / 评审检查表
- [ ] **4-pillar observability**: Critical datasets cover freshness, volume, distribution, and schema drift monitors.
- [ ] **Quantified SLAs**: Freshness lag, null/completeness floor, and primary-key uniqueness explicitly budgeted.
- [ ] **Safe backfills**: Partition-scoped, idempotent writes with dry-run validation and downstream change notice.
- [ ] **Clear ownership**: Every SLA alert maps to a team owner, channel, and runbook link (`https://example.com/...`).

## Example / 调用示例
```json
{
  "tool": "audit_dq_monitors",
  "args": {
    "datasets": [
      {
        "name": "mart.daily_revenue",
        "tier": "tier0",
        "monitors": ["freshness", "volume", "distribution", "schema"]
      }
    ]
  }
}
```
