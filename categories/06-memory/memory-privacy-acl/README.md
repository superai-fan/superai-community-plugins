# Memory Privacy ACL Auditor / 记忆隐私与权限审计器

Pure-Python (stdlib only, zero network) multi-tenant agent memory ACL evaluator, cross-tenant leak detector, policy hygiene auditor, and right-to-be-forgotten (RTBF) cascading deletion planner.

纯 Python（仅标准库、零网络）多租户智能体记忆 ACL 评估器、跨租户泄露检测器、策略卫生审计器与被遗忘权级联删除清单规划工具。

## Features / 核心特性

- **Deny-Overrides Predicate Evaluation**: Evaluates `read`/`write`/`delete` requests against tenant, role, namespace glob, classification level, and tag predicates.
- **Record-Level Memory Filtering**: Drops or redacts unauthorized memory entries while returning per-item audit reasons.
- **Cross-Tenant Leak Detection**: Flags cross-tenant references, namespace-tenant mismatches, public/wildcard sensitive tags, and overly broad rules.
- **Cascading RTBF Erasure Planner**: BFS traversal over `derived_from`, `parent_id`, and `refs` links with legal-hold retention checks and deterministic SHA-256 manifest digest.
- **Policy Coverage & Conflict Audit**: Finds shadowed rules, conflicting allow/deny scopes, overly broad wildcards, and computes a hygiene score.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
|------|------------------|-----------|
| `evaluate_access` | Evaluate access requests against ACL rules | 按 ACL 规则评估记忆访问请求 |
| `filter_memories` | Filter or redact records for a principal | 按主体权限过滤或脱敏记忆记录 |
| `detect_tenant_leaks` | Detect cross-tenant & sensitive-tag leak paths | 检测跨租户与敏感标签泄露路径 |
| `plan_erasure` | Build cascading RTBF deletion manifest with digest | 规划被遗忘权级联删除清单与摘要 |
| `audit_policy_coverage` | Find shadowed, conflicting & overly broad ACL rules | 审计冗余、冲突及过宽 ACL 策略 |

## CLI Usage / 命令行用法

```bash
python -m src.memory_privacy_acl --list-tools
python -m src.memory_privacy_acl --tool audit_policy_coverage --args '{"rules":[{"id":"r1","effect":"allow","tenant":"t1","namespace":"t1/*","actions":["read"]}]}'
```

## Python API / Python 调用示例

```python
from src import handle_tool

res = handle_tool("plan_erasure", {
    "subject_id": "user-42",
    "records": [
        {"id": "m1", "tenant_id": "t1", "subject_id": "user-42", "text": "profile"},
        {"id": "m2", "tenant_id": "t1", "derived_from": ["m1"], "text": "summary"},
    ],
})
print(res["result"]["manifest_digest"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
