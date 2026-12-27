---
name: billing-arch-skill
description: Bilingual SaaS metering and idempotent-ledger billing review skill for auditing double-entry invariants, usage aggregation, proration, tax hooks, and reconciliation checklists.
---

# SaaS Billing & Ledger Design Skill / SaaS 计量计费与账本架构评审技能包

## When to Use / 适用场景
- Designing usage-based metering, subscription plans, credit wallets, or double-entry revenue ledgers.
- Auditing billing pipelines before launching pricing changes, mid-cycle plan upgrades, or tax integrations.
- 在设计用量计费、订阅折算、复式记账账本或财务对账链路时执行架构评审。

## Workflow / 标准评审流程
1. **Verify Double-Entry Ledger / 校验复式账本**: Call `verify_double_entry_ledger` to confirm integer minor units, unique idempotency keys, and zero net imbalance (`sum(debits) == sum(credits)`) per journal entry.
2. **Audit Usage Metering / 审计用量计量**: Call `audit_usage_metering` to check idempotent event ingestion, late-event grace windows, UTC period boundaries, and integer minor-unit pricing.
3. **Check Proration Math / 核验按天折算**: Call `compute_proration_check` using exact integer minor units (`cents`) for mid-cycle plan upgrades/downgrades.
4. **Audit Tax & Reconciliation / 审计税务与对账**: Call `audit_tax_and_reconciliation` to verify immutable invoice snapshots, tax-hook coverage, credit-note reversals, and automated daily PSP reconciliation.
5. **Render Billing Review / 输出评审报告**: Call `render_billing_review` to emit a Markdown sign-off report (`READY`, `CONDITIONAL`, or `BLOCKED`).

## Review Rubric / 评审检查表
- [ ] **No floats for money**: Store and compute all monetary values in integer minor units (e.g., cents) + explicit currency code.
- [ ] **Double-entry invariant**: Every journal entry balances (`debits == credits`), append-only, reversed via credit notes rather than destructive edits.
- [ ] **Idempotent metering**: Deduplication key on every raw usage event; UTC period boundaries and defined late-event window.
- [ ] **Automated reconciliation**: Daily ledger-vs-PSP tie-out with variance alerts and documented discrepancy SLA.

## Example / 调用示例
```json
{
  "tool": "compute_proration_check",
  "args": {
    "old_plan_cents": 2000,
    "new_plan_cents": 5000,
    "days_remaining": 15,
    "days_in_cycle": 30,
    "currency": "USD"
  }
}
```
