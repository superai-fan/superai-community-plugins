# Cosign & DSSE Attestation Bundle Linter / Cosign 与 DSSE 证明包审计器

Offline metadata auditor for Sigstore/Cosign bundles, in-toto DSSE envelopes, Fulcio issuer/SAN constraints, Rekor transparency log entries, and artifact digest bindings. Pure Python 3.12 stdlib, zero network calls.

基于纯 Python 3.12 标准库的离线 Sigstore/Cosign 证明包与 in-toto DSSE 信封元数据审计器，核验签发者/SAN 约束、有效期、Rekor 透明度日志及摘要绑定，零网络调用。

## Features / 核心功能

- **DSSE Envelope Validation**: Verify `payloadType`, signature count, base64-shaped payload integrity hints, and expected `payload` SHA-256 bindings.
- **Issuer & SAN Identity Policy**: Enforce allowed OIDC issuers and regex/exact certificate identity patterns on keyless signing metadata.
- **Rekor Inclusion Audit**: Check transparency-log presence, integratedTime ordering against signing cert validity window, and positive logIndex.
- **Full Bundle Policy Evaluation**: Combine envelope, identity, digest, predicateType, and Rekor checks into a single pass/fail attestation verdict.
- **Multi-Artifact Release Audit**: Verify release manifests have complete, policy-compliant attestation coverage across every artifact digest.

## Tools / 工具列表

| Tool | Description (EN / ZH) |
| --- | --- |
| `lint_dsse_envelope` | Validate DSSE envelope structure and payloadType / 校验 DSSE 信封结构与负载类型 |
| `verify_signer_identity` | Enforce issuer/SAN regex constraints on signer metadata / 校验签发者与 SAN 身份约束 |
| `check_rekor_entry` | Audit Rekor transparency-log metadata and timestamps / 核验 Rekor 日志索引与时间戳 |
| `audit_bundle_policy` | Run end-to-end policy audit on an attestation bundle / 对完整证明包执行端到端策略审计 |
| `audit_release_coverage` | Check attestation coverage across release artifacts / 检查发布制品证明覆盖率 |

## CLI Usage / 命令行用法

```bash
python -m src.cosign_attest_lint --list-tools
python -m src.cosign_attest_lint --tool check_rekor_entry --args '{"entry":{"logIndex":42,"integratedTime":1767225600},"cert_not_before":"2026-01-01T00:00:00Z","cert_not_after":"2026-01-01T01:00:00Z"}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

res = handle_tool(
    "verify_signer_identity",
    {
        "signer": {"issuer": "https://issuer.example.org", "identity": "https://example.org/org/repo/.workflows/release.yml@refs/heads/main"},
        "allowed_issuers": ["https://issuer.example.org"],
        "identity_patterns": ["^https://example\\.org/org/repo/"],
    },
)
print(res["ok"], res["result"]["trusted"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
