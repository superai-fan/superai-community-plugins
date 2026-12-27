# Privacy-by-Design Engineering Review Kit / 默认隐私工程评审技能包

Offline privacy-by-design engineering review skill built with pure Python 3.12 stdlib and zero network calls.

基于纯 Python 3.12 标准库的离线默认隐私工程评审技能包，零网络调用，覆盖数据最小化、目的限定、授权记录完整性、默认加密配置与自动化删除链路验证。

## Features / 核心特性
- **Data minimization & purpose audit**: Flag PII/sensitive fields lacking explicit purposes, missing retention TTLs, or marked unnecessary for the feature.
- **Consent record auditor**: Check timestamp, policy version, lawful basis, capture channel, and revocation support across consent logs.
- **Encryption defaults check**: Validate at-rest encryption, TLS version floor, key rotation interval, and log/telemetry masking.
- **Automated deletion verifier**: Score erasure coverage across primary DB, replicas, caches, search indexes, analytics, and backup expiry against SLA days.
- **Markdown sign-off report**: Combine all checks into a review report with `PASS` / `CONDITIONAL` / `BLOCKED` gate status.

## Tools / 工具列表
| Tool | Description |
| --- | --- |
| `audit_data_inventory` | Audit personal data fields for minimization, purpose limitation, and retention TTL. |
| `audit_consent_records` | Audit consent records for completeness, policy versioning, and revocability. |
| `audit_encryption_defaults` | Check storage encryption, TLS version, key rotation, and PII log masking. |
| `verify_deletion_pipeline` | Validate end-to-end erasure coverage, receipts, and SLA deadlines. |
| `render_privacy_review` | Generate a Markdown privacy-by-design engineering review report. |

## CLI Usage / 命令行用法
```text
python -m src.data_privacy_kit --list-tools
python -m src.data_privacy_kit --tool audit_data_inventory --args '{"fields":[{"name":"contact_email","category":"pii","purpose":"receipts","retention_days":365,"required_for_feature":true}]}'
```

## Python API / Python 调用示例
```python
from src.data_privacy_kit import handle_tool

res = handle_tool(
    "audit_encryption_defaults",
    {
        "stores": [
            {
                "name": "users-db",
                "at_rest_encrypted": True,
                "algorithm": "AES-256-GCM",
                "tls_version": "1.3",
                "key_rotation_days": 90,
                "pii_masked_in_logs": True,
            }
        ]
    },
)
print(res["result"]["status"])
```

## License / 许可证
MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
