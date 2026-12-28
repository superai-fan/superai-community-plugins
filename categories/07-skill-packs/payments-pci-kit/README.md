# Payments Checkout & PCI-DSS Review Kit / 支付结算与 PCI-DSS 合规评审技能包

Offline payments, checkout, and PCI-DSS review skill built with pure Python 3.12 stdlib and zero network calls.

基于纯 Python 3.12 标准库的离线支付结算与 PCI-DSS 合规评审技能包，零网络调用，覆盖卡号令牌化、扣款幂等性、3DS/SCA 强认证、Webhook 异步对账、退款上限与拒付监控。

## Features / 核心特性
- **PCI tokenization audit**: Block raw PAN/CVV persistence and verify hosted tokenization, TLS 1.2+, and log redaction.
- **Charge & 3DS/SCA checker**: Enforce idempotency keys, server-side pricing, 3DS2/SCA coverage, and fraud checks.
- **Webhook reconciliation audit**: Validate signature verification, event-ID dedup, replay tolerance, and daily PSP tie-out.
- **Refund & chargeback readiness**: Check over-refund prevention, high-value refund approvals, evidence retention, and dispute-ratio thresholds.
- **Markdown sign-off report**: Combine all sections into a clear payments readiness report.

## Tools / 工具列表
| Tool | Description |
| --- | --- |
| `audit_pci_tokenization` | Audit PCI scope minimization, hosted tokenization, TLS floor, and log redaction. |
| `audit_charge_and_sca` | Audit idempotency keys, server-side pricing, 3DS2/SCA, and fraud controls. |
| `audit_webhook_reconciliation` | Verify webhook signatures, dedup, replay window, and daily PSP reconciliation. |
| `audit_refunds_chargebacks` | Audit refund caps, high-value approvals, evidence bundles, and dispute ratios. |
| `render_payments_review` | Render a Markdown payments checkout & PCI-DSS review report. |

## CLI Usage / 命令行用法
```text
python -m src.payments_pci_kit --list-tools
python -m src.payments_pci_kit --tool audit_pci_tokenization --args '{"stores_raw_pan":false,"stores_cvv":false,"uses_hosted_tokenization":true,"tls_min_1_2":true,"logs_redact_card_fields":true}'
```

## Python API / Python 调用示例
```python
from src.payments_pci_kit import handle_tool

res = handle_tool(
    "audit_refunds_chargebacks",
    {"prevents_over_refund": True, "dual_approval_high_value": True, "dispute_evidence_template": True, "chargeback_ratio_pct": 0.2},
)
print(res["result"]["status"])
```

## License / 许可证
MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
