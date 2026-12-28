# Kubernetes RBAC Least-Privilege Linter / Kubernetes RBAC 最小权限审计器

Pure-Python 3.12 stdlib offline Kubernetes RBAC Role, ClusterRole, and RoleBinding least-privilege auditor.
纯 Python 3.12 标准库离线 Kubernetes RBAC 角色与绑定最小权限审计插件。

- Homepage: <https://superai.fan/plugins/rbac-lint-k8s>
- License: MIT

## Features / 核心功能

- **Role & ClusterRole Linting**: Flags wildcard `*` verbs/resources/apiGroups, privilege-escalation verbs (`escalate`, `bind`, `impersonate`), sensitive credential store reads, `pods/exec`, `pods/attach`, and `nodes/proxy`.
  **角色规则审计**：识别通配符动作/资源/API 组、提权动词、敏感凭据读取、容器进入与节点代理权限。
- **Binding Hygiene Checks**: Detects `cluster-admin` bindings, broad `system:authenticated` / `system:unauthenticated` subjects, and `default` service-account overuse.
  **绑定关系审计**：检测 `cluster-admin` 绑定、宽泛用户组授权与默认 ServiceAccount 滥用。
- **Subject Access Evaluation**: Simulates `(subject, verb, resource, apiGroup, namespace)` authorization checks across Roles, ClusterRoles, and Bindings.
  **主体访问模拟**：离线模拟指定主体对资源的权限判定与命中角色溯源。
- **Scoped Role Rewrites**: Suggests concrete namespace-scoped, resource-named least-privilege Role templates to replace broad rules.
  **收敛改写建议**：为宽泛授权生成按命名空间与具体资源收紧的 Role 建议。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `audit_rbac_role` | Audit a Kubernetes Role or ClusterRole object for excessive permissions. |
| `audit_rbac_bindings` | Audit RoleBinding and ClusterRoleBinding objects for risky subjects/roles. |
| `check_subject_access` | Evaluate whether a subject can perform `(verb, resource)` under RBAC policies. |
| `suggest_scoped_role` | Produce least-privilege rewrite guidance for an overly broad Role. |
| `audit_rbac_bundle` | Run combined audit over a list of RBAC Role/ClusterRole/Binding objects. |

## CLI Usage / 命令行用法

```bash
python -m src.rbac_lint_k8s --list-tools
python -m src.rbac_lint_k8s --tool audit_rbac_role --args '{"role": {"kind": "ClusterRole", "metadata": {"name": "reader"}, "rules": [{"apiGroups": [""], "resources": ["pods"], "verbs": ["get", "list"]}]}}'
```

## Python API Example / Python 调用示例

```python
from src.rbac_lint_k8s import handle_tool

out = handle_tool("audit_rbac_role", {
    "role": {"kind": "Role", "metadata": {"name": "pod-ro", "namespace": "app"}, "rules": [{"apiGroups": [""], "resources": ["pods"], "verbs": ["get", "list"]}]}
})
print(out["ok"], out["result"]["verdict"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
