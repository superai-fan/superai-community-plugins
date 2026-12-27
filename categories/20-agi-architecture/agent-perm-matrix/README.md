# Multi-Agent RBAC & Tool Permission Matrix / 多智能体角色权限与工具矩阵审计器

`superai-agent-perm-matrix` is a pure-stdlib MCP plugin for resolving role inheritance, auditing multi-agent RBAC permission matrices, detecting toxic capability combinations, and rendering matrix summaries.

本插件为纯 Python 3.12 标准库实现的多智能体 RBAC 权限矩阵审计器，支持角色继承解析与成环检测、最小权限违背检查、高危权限组合识别及人工审批门禁核验。

## Tools / 工具清单

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `audit_matrix` | Resolves inherited role scopes, checks cycles, toxic combos, wildcard grants, and missing HITL gates on critical scopes. | 解析角色继承权限，检测继承环、高危组合、通配授权与高危能力缺失审批门禁。 |
| `check_access` | Answers whether a specific agent role is allowed to invoke a given tool or scope under the matrix. | 查询指定智能体角色是否允许调用目标工具或抽象权限范围。 |
| `diff_matrices` | Diffs baseline vs candidate RBAC matrices to surface newly granted permissions and privilege escalations. | 对比基线与候选权限矩阵，识别新增授权与提权风险。 |
| `render_matrix_md` | Renders a Markdown table showing roles vs effective tools/scopes and approval requirements. | 输出角色与有效工具/权限及审批要求的 Markdown 对照表。 |

## CLI Usage / 命令行用法

```bash
python -m src.agent_perm_matrix --list-tools
python -m src.agent_perm_matrix --tool check_access --args '{"roles":[{"name":"reader","tools":["fetch"]}],"tools":[{"name":"fetch","scopes":["fs:read"]}],"role":"reader","tool":"fetch"}'
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
