# Agent Tool Policy Firewall / 智能体工具调用策略网关

Pure-Python 3.12 stdlib pre-execution policy firewall for agent tool calls: enforces allowlists/denylists, argument constraints, rate caps, destructive-operation confirmations, dry-run simulation, and audit logs.
纯 Python 3.12 标准库执行前工具调用策略网关，实施工具与参数白名单/黑名单、调用频率上限、高危操作确认以及预演审计日志。

- Homepage: <https://superai.fan/plugins/agent-policy-gate>
- License: MIT

## Features / 核心功能

- **Tool Allowlist/Denylist Rules**: Evaluates exact names and glob prefixes (`read_*`, `delete_*`) with deny-overrides semantics and default-deny mode.
  **工具黑白名单**：支持精确匹配与通配前缀，默认拒绝且黑名单优先。
- **Argument Constraint Checks**: Validates required path/domain prefixes, blocked substrings, and maximum argument payload bytes before execution.
  **参数约束校验**：检查允许/禁止前缀、受限字段值及载荷体积上限。
- **Confirmation & Rate Caps**: Flags destructive operations requiring human confirmation (`confirm_required`) and enforces per-tool sliding-window rate caps across traces.
  **确认拦截与频率限流**：对破坏性动作触发人工确认，并在批量调用中强制每工具频控上限。
- **Dry-Run Trace Audit**: Replays a planned batch of calls without side effects and outputs `allow`/`confirm`/`deny` verdicts plus a structured SHA-256-tagged audit log.
  **批量预演与审计日志**：无副作用回放调用清单并生成带摘要哈希的结构化审计记录。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `evaluate_call` | Evaluate a single proposed tool call against a policy and emit verdict and audit entry. |
| `simulate_batch` | Dry-run a sequence of tool calls with per-tool rate caps and emit audit summary. |
| `validate_policy` | Validate a policy definition for conflicting allow/deny rules and invalid caps. |
| `explain_verdict` | Generate a human-readable explanation of why a call was allowed, denied, or paused. |

## CLI Usage / 命令行用法

```bash
python -m src.agent_policy_gate --list-tools
python -m src.agent_policy_gate --tool evaluate_call --args '{"call": {"tool": "delete_record", "args": {"id": 42}}, "policy": {"allow_tools": ["*"], "confirm_tools": ["delete_*"]}}'
```

## Python API Example / Python 调用示例

```python
from src.agent_policy_gate import handle_tool

out = handle_tool(
    "evaluate_call",
    {"call": {"tool": "read_doc", "args": {"path": "docs/guide.md"}}, "policy": {"allow_tools": ["read_*"]}},
)
print(out["ok"], out["result"]["decision"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
