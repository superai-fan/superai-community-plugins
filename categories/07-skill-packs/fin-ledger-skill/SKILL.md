---
name: fin-ledger-skill
description: Bilingual double-entry financial ledger and reconciliation review skill for auditing sum-zero invariants, idempotency keys, holds/captures, rounding policies, and hash-chained audit proofs.
---

# Financial Double-Entry Ledger Skill / 金融级复式账本与对账评审技能包

## When to Use / 适用场景
- Auditing wallet, escrow, payout, or multi-currency settlement ledgers before launch.
- Verifying pending authorization holds, partial captures, rounding rules, trial balance, and tamper-evident audit chains.
- 在钱包、担保账户、清结算复式账本评审，或试算平衡与防篡改审计证明校验时使用。

## Workflow / 标准评审流程
1. **Verify Sum-Zero Trial Balance / 校验试算平衡**: Call `verify_trial_balance` on signed postings (`amount_minor` integers) to confirm every journal and currency totals strictly `0`.
2. **Audit Holds & Captures / 审计冻结与入账**: Call `audit_holds_and_captures` to catch over-captures, expired un-released holds, and orphan settlement entries.
3. **Audit Rounding & Dust Policy / 审计舍入与尾差**: Call `audit_rounding_policy` using exact `Decimal` modes (`ROUND_HALF_EVEN`, `ROUND_HALF_UP`) and verify residual dust routes to a designated suspense/rounding account.
4. **Verify Audit Hash Chain / 校验哈希链证明**: Call `verify_audit_chain` to verify sequential SHA-256 link integrity over immutable ledger events.
5. **Render Ledger Review / 输出评审报告**: Call `render_fin_ledger_review` to generate a Markdown review report (`READY`, `CONDITIONAL`, or `BLOCKED`).

## Review Rubric / 评审检查表
- [ ] **Strict sum-zero per currency**: Every signed posting group sums to exactly `0` in integer minor units.
- [ ] **Bounded holds**: Pending holds expire automatically and cannot be over-captured.
- [ ] **Deterministic rounding**: Banker's rounding (`ROUND_HALF_EVEN`) or explicit policy with zero lost fractional cents.
- [ ] **Tamper-evident proofs**: Append-only events linked via sequential SHA-256 hash chain verified periodically.

## Example / 调用示例
```json
{
  "tool": "verify_trial_balance",
  "args": {
    "postings": [
      {"journal_id": "j1", "currency": "USD", "account": "cash", "amount_minor": 5000, "idempotency_key": "k1"},
      {"journal_id": "j1", "currency": "USD", "account": "liability", "amount_minor": -5000, "idempotency_key": "k1"}
    ]
  }
}
```
