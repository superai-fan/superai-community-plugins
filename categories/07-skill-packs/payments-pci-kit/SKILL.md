---
name: payments-pci-kit
description: Bilingual payments/checkout and PCI-DSS review skill for auditing tokenization, idempotent charges, 3DS/SCA, webhook reconciliation, refunds, and chargebacks.
---

# Payments Checkout & PCI-DSS Review Kit / 支付结算与 PCI-DSS 合规评审技能包

## When to Use / 适用场景
- Before launching card checkout, recurring charges, wallet top-ups, or refund workflows.
- Reducing PCI-DSS scope via hosted tokenization, hardening webhook processing, or preparing chargeback evidence pipelines.
- 在支付收银台上线、缩减 PCI-DSS 审计范围、加固异步对账与退款拒付流程时使用。

## Workflow / 标准评审流程
1. **Audit PCI Scope & Tokenization / 审计 PCI 范围与令牌化**: Call `audit_pci_tokenization` to verify zero raw PAN/CVV storage, hosted fields/tokenization, TLS 1.2+, and log redaction.
2. **Audit Charge & 3DS/SCA Safety / 审计扣款幂等与 3DS/SCA**: Call `audit_charge_and_sca` for idempotency keys, server-side amount calculation, 3DS2/SCA flows, and replay protection.
3. **Audit Webhook Reconciliation / 审计 Webhook 对账**: Call `audit_webhook_reconciliation` for signature verification, event-ID dedup, timestamp tolerance, and daily PSP settlement tie-out.
4. **Audit Refunds & Chargebacks / 审计退款与拒付**: Call `audit_refunds_chargebacks` to check partial-refund caps, dual approval on high-value refunds, evidence bundles, and dispute rate ceilings.
5. **Render Sign-Off Report / 输出评审报告**: Call `render_payments_review` to generate a Markdown review report (`READY`, `CONDITIONAL`, or `BLOCKED`).

## Review Rubric / 评审检查表
- [ ] **No raw card data**: Never store CVV/PAN; use hosted fields/tokenization to keep SAQ-A/A-EP scope minimal.
- [ ] **Idempotent server-priced charges**: Server computes authoritative amount; idempotency key mandatory on charge/refund calls.
- [ ] **Verified async webhooks**: HMAC signature verified, event dedup active, daily settlement reconciliation alerts on mismatch.
- [ ] **Controlled disputes**: Refund total <= captured amount; dispute evidence workflow ready and chargeback ratio < 0.75%.

## Example / 调用示例
```json
{
  "tool": "audit_pci_tokenization",
  "args": {
    "stores_raw_pan": false,
    "stores_cvv": false,
    "uses_hosted_tokenization": true,
    "tls_min_1_2": true,
    "logs_redact_card_fields": true
  }
}
```
