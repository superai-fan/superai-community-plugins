---
name: data-privacy-kit
description: Bilingual privacy-by-design engineering review skill for auditing data minimization, purpose limitation, consent records, encryption defaults, and automated deletion verification.
---

# Privacy-by-Design Engineering Review Kit / 默认隐私工程评审技能包

## When to Use / 适用场景
- Before launching features that collect, process, enrich, or retain personal data.
- During periodic privacy audits covering consent provenance, encryption hygiene, and erasure SLAs.
- 在涉及个人数据采集、画像、存储与删除的新功能上线前，进行默认隐私工程合规评审。

## Workflow / 标准评审流程
1. **Inventory Collected Fields / 盘点采集字段**: Call `audit_data_inventory` to check data minimization, explicit purpose tags, lawful basis, retention TTLs, and unnecessary high-sensitivity fields.
2. **Audit Consent Records / 审计授权记录**: Call `audit_consent_records` to verify every consent entry carries subject ID, purpose, policy version, timestamp, capture channel, and revocation mechanism.
3. **Verify Encryption Defaults / 核验默认加密**: Call `audit_encryption_defaults` to confirm at-rest encryption, TLS 1.2+/1.3 in transit, KMS key rotation, and PII masking in logs/analytics.
4. **Test Deletion Pipeline / 验证自动化删除链路**: Call `verify_deletion_pipeline` across primary stores, replicas, caches, search indexes, backups, and downstream exports against the erasure SLA.
5. **Render Review Report / 输出评审报告**: Call `render_privacy_review` to generate a Markdown sign-off artifact with `PASS`, `CONDITIONAL`, or `BLOCKED` status.

## Review Rubric / 评审检查表
- [ ] **Minimization & purpose binding**: Every collected field maps to an active product purpose; unused or speculative PII fields are dropped.
- [ ] **Bounded retention**: Every personal data table or topic defines a numeric retention TTL with automated expiry.
- [ ] **Auditable consent**: Consent records store immutable timestamps, policy version, source, and easy opt-out/revocation flags.
- [ ] **Strong encryption by default**: At-rest encryption enabled, TLS 1.2+ enforced, rotation interval <= 365 days, zero raw PII in logs.
- [ ] **End-to-end erasure**: Automated deletion covers primary, cache, search, warehouse, and backup expiry within the stated SLA (e.g., 30 days) with auditable completion receipts.

## Example / 调用示例
```json
{
  "tool": "audit_data_inventory",
  "args": {
    "fields": [
      {
        "name": "contact_email",
        "category": "pii",
        "purpose": "transactional_receipts",
        "retention_days": 365,
        "required_for_feature": true
      }
    ]
  }
}
```
