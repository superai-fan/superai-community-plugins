# ACL & RBAC Matrix Planner / ACL/RBAC 访问控制规划器

Pure-Python 3.12 stdlib hierarchical RBAC/ABAC access-control policy evaluator, redundancy/shadow auditor, Segregation of Duties (SoD) checker, policy differ, and least-privilege planner.
纯 Python 3.12 标准库分层 RBAC/ABAC 访问控制策略裁决、冗余/遮蔽检查、职责分离（SoD）冲突检测、版本差异对比与最小权限规划工具。

- Homepage: <https://superai.fan/plugins/acl-matrix-planner>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Deny-Overrides RBAC/ABAC Evaluation**: Evaluates `(subject, action, resource, env)` with role inheritance, glob wildcards, attribute conditions, and explicit deny precedence.
  **拒绝优先 RBAC/ABAC 裁决**：支持角色继承、通配符匹配、环境属性条件及显式拒绝优先策略评估。
- **Redundant & Shadowed Grant Audit**: Detects wildcard shadowing, duplicate/inherited redundant grants, overly broad `*` permissions, and inheritance cycles.
  **冗余与遮蔽授权审计**：发现重复授权、被拒绝规则遮蔽的允许规则、过宽通配符授权及继承环路。
- **SoD Conflict Detection**: Flags subjects holding mutually exclusive roles or conflicting action pairs (e.g. `payment:create` + `payment:approve`).
  **职责分离（SoD）冲突检查**：识别同时拥有互斥角色或冲突动作组合的主体。
- **Policy Diff & Least-Privilege Planning**: Highlights privilege escalations between revisions and proposes minimal unused-grant pruning based on observed usage logs.
  **策略差异与最小权限收敛**：标注版本间提权风险，并基于观测访问记录生成最小权限裁剪建议。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `evaluate_access` | Evaluate a `(subject, action, resource, env)` request with deny-overrides. |
| `audit_policy_grants` | Detect redundant grants, shadowed allows, wildcard risks, and inheritance cycles. |
| `detect_sod_conflicts` | Check Segregation of Duties (SoD) conflicts across subjects and effective roles. |
| `diff_policies` | Compare two policy revisions and classify escalations vs tightenings. |
| `plan_least_privilege` | Identify unused grants from observed usage and propose a pruned policy. |

## CLI Usage / 命令行用法

```bash
python -m src.acl_matrix_planner --list-tools
python -m src.acl_matrix_planner --tool evaluate_access --args '{"policy": {"bindings": {"alice": ["viewer"]}, "rules": [{"id": "r1", "role": "viewer", "effect": "allow", "action": "docs:read", "resource": "docs/*"}]}, "subject": "alice", "action": "docs:read", "resource": "docs/spec"}'
```

## Python API Example / Python 调用示例

```python
from src.acl_matrix_planner import handle_tool

policy = {
    "bindings": {"alice": ["viewer"]},
    "rules": [{"id": "r1", "role": "viewer", "effect": "allow", "action": "docs:read", "resource": "docs/*"}],
}
out = handle_tool("evaluate_access", {"policy": policy, "subject": "alice", "action": "docs:read", "resource": "docs/readme"})
print(out["ok"], out["result"]["decision"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
