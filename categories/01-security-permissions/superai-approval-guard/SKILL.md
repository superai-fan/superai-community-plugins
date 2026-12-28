---
name: superai-approval-guard
description: Clean-room least-privilege authorization policy engine classifying tool calls into ALLOW, PROMPT, or DENY with workspace path-boundary enforcement.
license: MIT
category: security-permissions
---

# SuperAI Approval Guard / SuperAI 自动授权与风险审查引擎

## When to Use / 触发场景

工具调用自动授权、高危操作拦截、工作区越界检查、执行计划批量风控

## CLI & Tool Dispatch / 调用规范

List available tool schemas:

```bash
python -m src.approval_guard --list-tools
```

Execute a tool action with JSON arguments:

```bash
python -m src.approval_guard --tool <tool_name> --args '{}'
```

## Safety & Clean-Room Boundaries / 安全边界

- 100% pure Python standard library (`Python 3.11+`), zero third-party telemetry or hidden network calls.
- Compatible with **SuperAI**, **MCP**, and **SKILL.md** workflows under the **MIT License**.
