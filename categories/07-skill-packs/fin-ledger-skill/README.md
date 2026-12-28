# Financial Double-Entry Ledger Skill / 金融级复式账本与对账评审技能包

Offline double-entry financial ledger and reconciliation review skill built with pure Python 3.12 stdlib and zero network calls.

基于纯 Python 3.12 标准库的离线金融级复式账本与对账评审技能包，零网络调用，覆盖借贷归零试算平衡、预授权冻结与入账、舍入尾差策略及 SHA-256 哈希链审计证明验证。

## Features / 核心特性
- **Signed sum-zero trial balance**: Validate integer minor-unit postings balance to `0` per journal and per currency.
- **Holds & captures auditor**: Catch over-captures, negative releases, expired active holds, and missing expiry policies.
- **Rounding & dust allocator**: Compare `ROUND_HALF_EVEN` vs `ROUND_HALF_UP` split results and ensure remainder dust is allocated explicitly.
- **Hash-chain audit verifier**: Verify SHA-256 linked append-only ledger proofs detect tampering or gaps.
- **Markdown sign-off report**: Combine all checks into an audit-ready review artifact.

## Tools / 工具列表
| Tool | Description |
| --- | --- |
| `verify_trial_balance` | Verify signed integer postings sum to zero per journal and per currency. |
| `audit_holds_and_captures` | Check pending holds, capture limits, expiry, and release hygiene. |
| `audit_rounding_policy` | Test Decimal rounding allocation across splits and verify zero lost remainder. |
| `verify_audit_chain` | Verify sequential SHA-256 hash-chain integrity for immutable ledger events. |
| `render_fin_ledger_review` | Render a Markdown financial ledger & reconciliation review report. |

## CLI Usage / 命令行用法
```text
python -m src.fin_ledger_skill --list-tools
python -m src.fin_ledger_skill --tool audit_rounding_policy --args '{"total_minor":100,"weights":[1,1,1],"mode":"ROUND_HALF_EVEN"}'
```

## Python API / Python 调用示例
```python
from src.fin_ledger_skill import handle_tool

res = handle_tool(
    "verify_trial_balance",
    {"postings": [{"journal_id": "j1", "currency": "USD", "account": "a", "amount_minor": 100}, {"journal_id": "j1", "currency": "USD", "account": "b", "amount_minor": -100}]},
)
print(res["result"]["status"])
```

## License / 许可证
MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
