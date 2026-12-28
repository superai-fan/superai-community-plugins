# Playbook Step Simulator / 运维剧本分支推演模拟器

Pure-Python 3.12 stdlib deterministic operational playbook/runbook simulator with branching logic, preconditions, manual gates, failure-path sweeps, and checklist generation.
纯 Python 3.12 标准库确定性运维剧本与手册推演模拟器，支持分支跳转、前置条件、人工审批门控、故障路径遍历与检查清单导出。

- Homepage: <https://superai.fan/plugins/playbook-step-sim>
- License: MIT

## Features / 核心功能

- **Branching Step Engine**: Simulates `command`, `verify`, `manual_gate`, and `rollback` steps with `on_success`/`on_failure` routing and loop protection.
  **分支步骤引擎**：模拟执行、验证、人工门控与回滚四类步骤及成败分支跳转与防死循环保护。
- **Precondition Evaluation**: Evaluates structured precondition predicates (`eq`, `neq`, `gt`, `gte`, `lt`, `lte`, `in`, `exists`) against runtime context variables.
  **前置条件求值**：对上下文变量执行类型化谓词校验以决定步骤执行或跳过。
- **Failure-Path Coverage**: Sweeps simulated failure at every non-rollback step to verify rollback or safe termination.
  **故障路径覆盖**：遍历各步骤失败场景以验证回滚与安全收敛能力。
- **Safety Audit & Checklist Export**: Scores runbook safety (gates, verify steps, rollback links) and exports a crisp Markdown checklist.
  **安全审计与清单导出**：评估剧本防护完备度并渲染可读 Markdown 执行清单。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `validate_playbook` | Validate playbook step kinds, IDs, transition targets, and reachability. |
| `simulate_playbook` | Simulate deterministic branching execution with context and failure overrides. |
| `trace_failure_paths` | Sweep failure injection across every action/verify step. |
| `render_checklist` | Render a Markdown operational runbook checklist. |
| `audit_playbook_safety` | Score playbook guardrails: gates, verification, rollback, and timeouts. |

## CLI Usage / 命令行用法

```bash
python -m src.playbook_step_sim --list-tools
python -m src.playbook_step_sim --tool simulate_playbook --args '{"playbook": {"name": "drain", "steps": [{"id": "gate", "kind": "manual_gate", "on_success": "verify"}, {"id": "verify", "kind": "verify"}]}, "gate_approvals": {"gate": true}}'
```

## Python API Example / Python 调用示例

```python
from src.playbook_step_sim import handle_tool

pb = {
    "name": "restart-flow",
    "steps": [
        {"id": "s1", "kind": "command", "action": "drain_worker", "on_success": "s2", "on_failure": "rb"},
        {"id": "s2", "kind": "verify", "action": "check_health", "on_failure": "rb"},
        {"id": "rb", "kind": "rollback", "action": "restore_worker"},
    ],
}
out = handle_tool("simulate_playbook", {"playbook": pb, "step_outcomes": {"s2": "fail"}})
print(out["ok"], out["result"]["final_status"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
