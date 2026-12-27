# SaaS Billing & Ledger Design Skill / SaaS 计量计费与账本架构评审技能包

Offline SaaS metering and idempotent-ledger billing review skill built with pure Python 3.12 stdlib and zero network calls.

基于纯 Python 3.12 标准库的离线 SaaS 计量计费与复式账本评审技能包，零网络调用，覆盖复式记账不变量验证、用量聚合幂等性、整数分精确折算、税务快照与财务对账检查。

## Features / 核心特性
- **Double-entry ledger verifier**: Enforce integer minor units, balanced debit/credit journals, currency consistency, and unique idempotency keys.
- **Usage metering auditor**: Check ingestion idempotency, late-event grace window, UTC boundaries, and explicit aggregation rules.
- **Exact proration calculator**: Compute mid-cycle upgrade/downgrade credits and charges in integer cents using deterministic rounding.
- **Tax & reconciliation audit**: Validate immutable invoice snapshots, tax hooks, append-only reversals, and daily PSP reconciliation SLAs.
- **Markdown sign-off report**: Combine all sections into an executive-ready billing review.

## Tools / 工具列表
| Tool | Description |
| --- | --- |
| `verify_double_entry_ledger` | Validate journal entries balance (`debit == credit`), integer amounts, and unique idempotency keys. |
| `audit_usage_metering` | Audit metering pipeline idempotency, late-event windows, UTC periods, and units. |
| `compute_proration_check` | Compute exact integer-cent mid-cycle plan proration credit, charge, and net due. |
| `audit_tax_and_reconciliation` | Check tax calculation hooks, immutable invoices, reversals, and reconciliation SLA. |
| `render_billing_review` | Render a Markdown SaaS billing & ledger architecture review report. |

## CLI Usage / 命令行用法
```text
python -m src.billing_arch_skill --list-tools
python -m src.billing_arch_skill --tool compute_proration_check --args '{"old_plan_cents":2000,"new_plan_cents":5000,"days_remaining":15,"days_in_cycle":30}'
```

## Python API / Python 调用示例
```python
from src.billing_arch_skill import handle_tool

res = handle_tool(
    "verify_double_entry_ledger",
    {"entries": [{"idempotency_key": "inv-1", "currency": "USD", "lines": [{"account": "ar", "side": "debit", "amount_minor": 1000}, {"account": "rev", "side": "credit", "amount_minor": 1000}]}]},
)
print(res["result"]["status"])
```

## License / 许可证
MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
