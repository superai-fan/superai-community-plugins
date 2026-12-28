# Declarative Policy Engine (Rego-Lite) / 声明式策略决策引擎

Pure-Python 3.12 stdlib declarative allow/deny policy engine inspired by OPA/Rego.
纯 Python 3.12 标准库声明式允许/拒绝策略引擎，支持规则求值、轨迹解释、单元测试与冲突检测。

- Homepage: <https://superai.fan/plugins/policy-rego-lite>
- License: MIT

## Features / 核心功能

- **Zero-Eval Declarative Rules**: Evaluates dotted-path fields (`input.user.role`, `data.admins`) across operators (`eq`, `ne`, `in`, `not_in`, `contains`, `startswith`, `endswith`, `gt`, `gte`, `lt`, `lte`, `exists`, `matches`) with `default_allow: false`.
  **零动态执行规则求值**：支持点分路径与丰富条件运算符，默认拒绝并支持 deny-overrides / priority 语义。
- **Decision Traces & Explanations**: Emits exact rule firing traces, matched conditions, and human-readable decision explanations.
  **决策轨迹与解释**：输出每条规则的命中状态与可读决策依据。
- **Policy Unit Assertions**: Executes test suites of `(input, expect_allow, expect_rule)` assertions with pass/fail summaries.
  **策略单元测试**：批量运行预期放行/拒绝断言并返回通过率明细。
- **Conflict & Shadow Detection**: Finds allow/deny rules with identical condition signatures or unreachable lower-priority duplicates.
  **冲突与遮蔽检测**：识别同条件相反效果的冲突规则与冗余条目。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `evaluate_policy` | Evaluate a policy bundle against input and optional facts/data. |
| `run_policy_tests` | Run unit assertion test cases against a declarative policy bundle. |
| `detect_rule_conflicts` | Detect conflicting allow/deny rules and duplicate conditions. |
| `explain_decision` | Return a concise trace explaining why input was allowed or denied. |
| `validate_policy_bundle` | Validate policy bundle schema, rule IDs, operators, and regex syntax. |

## CLI Usage / 命令行用法

```bash
python -m src.policy_rego_lite --list-tools
python -m src.policy_rego_lite --tool validate_policy_bundle --args '{"policy": {"rules": [{"id": "r1", "effect": "allow", "when": [{"field": "input.role", "op": "eq", "value": "admin"}]}]}}'
```

## Python API Example / Python 调用示例

```python
from src.policy_rego_lite import handle_tool

out = handle_tool("evaluate_policy", {
    "policy": {"rules": [{"id": "r1", "effect": "allow", "when": [{"field": "input.role", "op": "eq", "value": "editor"}]}]},
    "input": {"role": "editor"},
})
print(out["ok"], out["result"]["allow"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
