---
name: sec-threat-skill
description: Security architecture design-review skill guiding OWASP and zero-trust checklists across authn, authz, input validation, cryptography, logging, and supply chain; scores control coverage, flags missing mitigations, and emits sign-off memos. / 安全架构设计评审技能包，覆盖认证、授权、输入校验、密码学、日志审计与供应链六大控制域。
---

# Security Design Review Skill / 安全架构评审技能包

Use this skill during architecture design reviews, pre-launch security readiness gates, and zero-trust compliance checks.
在架构设计评审、上线前安全门禁和零信任合规检查时使用本技能。

## Six Control Domains / 六大控制域

1. **Authentication (`authn`)**: Strong identity verification, short-lived tokens, MFA for privileged flows, no hardcoded credentials.
2. **Authorization (`authz`)**: Default-deny RBAC/ABAC, explicit tenant isolation, object-level access checks.
3. **Input Validation (`input_validation`)**: Strict schema validation, parameterized queries, upload/size limits, rate limiting.
4. **Cryptography (`cryptography`)**: TLS in transit, AEAD encryption at rest for sensitive data, modern password/hash algorithms, automated key rotation.
5. **Logging & Monitoring (`logging_monitoring`)**: Audit trail for privileged actions, zero sensitive tokens/PII in logs, anomaly alerting.
6. **Supply Chain (`supply_chain`)**: Pinned dependencies, integrity checksums/SBOM, least-privilege runtime permissions, CI scan gates.

## Recommended Workflow / 推荐工作流

1. **Build Checklist (`build_review_checklist`)**: Tailor required controls by exposure (`internal`/`partner`/`public`) and data sensitivity (`low`/`moderate`/`high`/`restricted`).
2. **Audit Design Gaps (`audit_design_gaps`)**: Inspect architecture specs for missing mitigations (plaintext transport, weak hashes, missing rate limits, missing tenant checks, unpinned dependencies).
3. **Score Control Coverage (`score_control_coverage`)**: Record `pass`/`partial`/`missing`/`na` per control and compute domain + overall weighted scores.
4. **Evaluate Sign-Off Gate (`evaluate_signoff_gate`)**: Produce `approved`, `conditional_approval`, `changes_required`, or `blocked` taking critical gaps and time-bounded exceptions into account.
5. **Emit Memo (`render_signoff_memo`)**: Render a clean Markdown security architecture sign-off memo ready for review records.

## Gate Rubric / 门禁准则

- `approved`: Score >= 85, zero critical/high unresolved gaps, zero missing critical controls.
- `conditional_approval`: Score >= 70, zero critical gaps, all exceptions carry owners and expiry dates.
- `changes_required`: Score 50-69 or high-severity gaps without approved mitigation/exception.
- `blocked`: Score < 50 or any unresolved critical security blocker.

## Example / 示例

```python
from src.sec_threat_skill import handle_tool

checklist = handle_tool(
    "build_review_checklist",
    {"exposure": "public", "data_sensitivity": "high"},
)
print(checklist["result"]["total_controls"])
```

## Anti-Patterns to Avoid / 应避免的反模式

- Deferring authorization and tenant isolation checks to client-side code.
- Accepting indefinite security exceptions without an owner or expiration date.
- Logging bearer tokens, credentials, or raw PII during error debugging.
