# Approval Gate Flow Engine / 多级审批门控引擎

Pure-Python 3.12 stdlib multi-stage human-in-the-loop approval policy engine with quorum rules, escalations, delegations, conflict-of-interest checks, and deterministic hash-chained audit logs.
纯 Python 3.12 标准库多级人工审批门控策略引擎，支持法定人数规则、超时升级、委托与利益冲突校验及哈希链审计日志。

- Homepage: <https://superai.fan/plugins/approval-gate-flow>
- License: MIT

## Features / 核心功能

- **Sequential & Parallel Gates**: Supports multi-stage `sequential` and `parallel` policies with `all`, `any`, and `quorum` stage rules.
  **串行与并行门控**：支持多阶段串并行模式以及全票、任一与法定人数审批规则。
- **Conflict-of-Interest & Delegation**: Blocks self-approval (`requester != approver`), resolves authorized delegations, and prevents double-voting by effective approver identity.
  **利益冲突与委托**：默认禁止自审自批，支持授权委托映射并按有效审批人身份去重。
- **Escalation Timers**: Identifies overdue pending stages and emits escalation targets with elapsed/overdue minutes.
  **超时升级计时**：自动检测逾期审批阶段并输出升级接收人与超时时长。
- **Hash-Chained Audit Log**: Produces deterministic SHA-256 hash-chained records covering accepted/rejected votes, escalations, and final decisions.
  **哈希链审计日志**：生成可校验的确定性 SHA-256 哈希链审计记录。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `validate_policy` | Validate multi-stage approval policy definitions and delegation rules. |
| `evaluate_gate` | Evaluate approval actions against policy, CoI, delegation, and quorum rules. |
| `check_escalations` | Report overdue stages and escalation targets at a given timestamp. |
| `build_audit_log` | Generate a deterministic SHA-256 hash-chained audit log for a gate evaluation. |
| `simulate_approval_path` | Summarize minimum remaining approvals and blockers for each stage. |

## CLI Usage / 命令行用法

```bash
python -m src.approval_gate_flow --list-tools
python -m src.approval_gate_flow --tool validate_policy --args '{"policy": {"mode": "sequential", "stages": [{"id": "lead", "rule": "any", "approvers": ["alice", "bob"]}]}}'
```

## Python API Example / Python 调用示例

```python
from src.approval_gate_flow import handle_tool

policy = {
    "mode": "sequential",
    "stages": [{"id": "sec", "rule": "quorum", "quorum": 2, "approvers": ["alice", "bob", "carol"]}],
}
out = handle_tool(
    "evaluate_gate",
    {
        "policy": policy,
        "requester": "dave",
        "actions": [
            {"actor": "alice", "stage": "sec", "decision": "approve", "t_min": 5},
            {"actor": "bob", "stage": "sec", "decision": "approve", "t_min": 12},
        ],
    },
)
print(out["ok"], out["result"]["status"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
