# Prepaid Credit & Quota Ledger Auditor / 预付额度账本与对账审计器

`superai-credit-ledger-audit` is a pure Python stdlib MCP plugin that audits prepaid credit and quota ledgers for double-entry conservation, grant/burn/expiry/refund invariants, negative-balance leaks, duplicate transactions, and balance sheet reconciliation.

`superai-credit-ledger-audit` 是一个纯 Python 标准库实现的 MCP 插件，用于审计预付额度与配额账本：验证复式借贷守恒、发放/消耗/过期/退款不变量、透支泄漏、重复幂等键与账户快照对账。

## Tools / 工具列表

1. **`verify_double_entry_ledger`** — Check journal entries for balanced debits and credits, valid entry signs, duplicate `tx_id`/`idempotency_key`, and non-empty account references.
   - 校验复式分录的借贷平衡、金额符号、重复交易 ID / 幂等键及账户完整性。
2. **`audit_credit_lifecycle`** — Replay ordered `grant`, `burn`, `expire`, `refund`, and `adjust` events per account, flagging negative-balance leaks, over-refunds, burn-after-expiry, and duplicate transactions.
   - 按账户回放发放、扣减、过期、退款与调账事件，检测透支泄漏、超额退款、过期后扣费及重复流水。
3. **`reconcile_account_snapshots`** — Compare replayed ledger balances against reported account snapshot balances and list variance accounts beyond tolerance.
   - 将流水回放余额与账户快照余额逐一核对，输出超出容差范围的差异账户清单。
4. **`generate_audit_summary`** — Run lifecycle verification, optional double-entry checks, and snapshot reconciliation in a single call with an integrity score.
   - 一键执行全链路账本审计，输出异常汇总、完整性评分与修复优先级。

## CLI Usage / 命令行用法

```bash
python -m src.credit_ledger_audit --list-tools

python -m src.credit_ledger_audit --tool audit_credit_lifecycle --args '{"events":[{"tx_id":"t1","account_id":"acct_1","event_type":"grant","amount":100,"timestamp":"2026-12-01T00:00:00"},{"tx_id":"t2","account_id":"acct_1","event_type":"burn","amount":40,"timestamp":"2026-12-02T00:00:00"}]}'
```

## Testing / 测试

```bash
python -m pytest -q
```

## Security & Privacy / 安全与隐私

- 100% Python 3.12 stdlib, zero external dependencies, zero network access.
- All ledger auditing executes locally with exact `Decimal` arithmetic.
