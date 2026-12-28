# RBAC/ABAC Policy Evaluator / RBAC/ABAC 策略评估器

Pure-Python 3.12 stdlib declarative RBAC/ABAC least-privilege policy engine for Agent & MCP tool calls.
纯 Python 3.12 标准库声明式 RBAC/ABAC 最小权限策略引擎，用于智能体与 MCP 工具调用授权。

- Homepage: <https://superai.fan>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Access Evaluation (`evaluate_access`)**: Default-deny RBAC/ABAC evaluation with role inheritance (cycle-safe), glob matching on actions/resources, attribute conditions (`eq`, `ne`, `in`, `not_in`, `prefix`, `gt`, `gte`, `lt`, `lte`, `exists`), explicit-deny precedence, and a step-by-step `decision_trace`.
  **访问决策评估**：默认拒绝、支持防环角色继承、通配符匹配、属性条件判断、显式拒绝优先与完整决策追踪。
- **Policy Linter (`validate_policy`)**: Detects inheritance cycles, duplicate rule IDs, invalid operators, and overly broad wildcard allow rules.
  **策略体检**：检测继承环、重复规则 ID、非法操作符及过宽泛通配符授权。
- **Batch Evaluation (`batch_evaluate`)**: Evaluates multiple requests in one call and summarizes allow/deny counts.
  **批量评估**：一次评估多个请求并统计允许/拒绝数量。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `evaluate_access` | Evaluate a single Agent/MCP tool call against an RBAC/ABAC policy. |
| `validate_policy` | Lint a policy document for errors and least-privilege warnings. |
| `batch_evaluate` | Evaluate multiple access requests and return summary stats. |

## CLI Usage / 命令行用法

```bash
python -m src.rbac_policy_eval --list-tools
python -m src.rbac_policy_eval --tool validate_policy --args '{"policy": {"roles": {}, "rules": []}}'
```

## Python API Example / Python 调用示例

```python
from src.rbac_policy_eval import handle_tool

out = handle_tool("evaluate_access", {
    "request": {"subject": "agent-a", "roles": ["reader"], "action": "tool:read", "resource": "doc:1"},
    "policy": {"rules": [{"id": "r1", "effect": "allow", "roles": ["reader"], "actions": ["tool:read"], "resources": ["doc:*"]}]},
})
print(out["result"]["decision"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
