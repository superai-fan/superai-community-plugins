# Cloud KMS Key-Policy & Grant Auditor / 云 KMS 密钥策略与授权审计器

Offline least-privilege auditor for cloud KMS resource-based key policies and temporary grants. Flags wildcard principals, broad admin actions, cross-account decrypt/schedule-deletion grants, missing encryption-context conditions, and missing break-glass admin separation. Pure Python 3.12 stdlib, zero network calls.

用于云 KMS 资源密钥策略与临时授权（Grants）的离线最小权限审计器：识别通配符主体、过宽管理权限、跨账号解密或计划删除授权、缺失加密上下文约束及应急管理路径风险。纯 Python 3.12 标准库实现，零网络调用。

## Features / 核心功能

- **Wildcard & Broad Action Detection**: Flag `Principal: "*"`, `kms:*`, and unconditioned `Decrypt`/`ScheduleKeyDeletion`/`PutKeyPolicy` statements.
- **Cross-Account Exposure Check**: Identify principals outside trusted account IDs receiving sensitive key permissions.
- **Grant Hygiene Audit**: Evaluate KMS grants for excessive lifetimes, missing `constraints.encryptionContextEquals`, and unrestricted `retiringPrincipal`.
- **Break-Glass Lockout Detection**: Warn when key policy grants no recovery/admin principal (risking orphaned unmanageable keys).
- **Least-Privilege Policy Diff**: Produce tightened statement recommendations replacing wildcards with scoped actions and conditions.

## Tools / 工具列表

| Tool | Description (EN / ZH) |
| --- | --- |
| `audit_key_policy` | Audit a KMS key policy JSON document for least privilege / 审计 KMS 密钥策略最小权限 |
| `audit_kms_grants` | Audit temporary KMS grants for constraints and scope / 审计 KMS 临时授权范围与约束 |
| `check_lockout_risk` | Detect unmanageable key lockout or missing break-glass / 检查密钥管理锁死与应急路径 |
| `suggest_hardened_policy` | Generate least-privilege tightened statement suggestions / 生成最小权限收紧策略建议 |
| `evaluate_key_fleet` | Aggregate policy risk scores across multiple KMS keys / 汇总多把 KMS 密钥风险评分 |

## CLI Usage / 命令行用法

```bash
python -m src.kms_key_policy --list-tools
python -m src.kms_key_policy --tool audit_key_policy --args '{"owner_account":"111122223333","policy":{"Statement":[{"Sid":"Bad","Effect":"Allow","Principal":"*","Action":"kms:*"}]}}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

res = handle_tool(
    "audit_key_policy",
    {
        "owner_account": "111122223333",
        "policy": {
            "Statement": [
                {
                    "Sid": "Admin",
                    "Effect": "Allow",
                    "Principal": {"account": "111122223333", "role": "kms-admin"},
                    "Action": ["kms:DescribeKey", "kms:PutKeyPolicy"],
                }
            ]
        },
    },
)
print(res["ok"], res["result"]["score"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
