# Agent Tool Capability & Sandbox Planner / 智能体工具权限与沙箱策略引擎

`superai-tool-sandbox-policy` is a pure-stdlib MCP plugin for least-privilege capability planning, tool-chain taint analysis, HITL approval checklist generation, and policy diff auditing.

本插件为纯 Python 3.12 标准库实现的工具权限规划与沙箱策略评估引擎，支持最小权限校验、多步工具链污点传播分析、人工审批清单生成及策略漂移审计。

## Tools / 工具清单

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `evaluate_capabilities` | Checks requested abstract scopes (`fs:read`, `fs:write`, `net:egress`, `proc:spawn`, `secret:read`, etc.) against a sandbox policy, flags wildcards and unused grants, and computes least-privilege scopes. | 依据沙箱策略评估工具申请的抽象权限范围，识别通配过度授权、未用权限与违禁能力，输出最小权限建议集。 |
| `analyze_tool_chain` | Propagates taint labels across multi-step tool chains and detects toxic combinations and privilege escalation paths. | 在多步工具调用链上追踪污点标签传播，识别高危组合与越权提升路径。 |
| `build_hitl_checklist` | Generates risk-tiered HITL approval checklists (`auto_allow`, `log_and_allow`, `hitl_confirm`, `dual_control`, `block`) with guardrails and verification prompts. | 按风险等级生成人机协同审批清单，附带核验问题、回滚前置条件与速率/有效期护栏。 |
| `diff_policies` | Compares baseline and candidate sandbox policies to detect permission creep and output a compliance gate verdict. | 对比基线与候选沙箱策略，检测权限膨胀、放宽限制与删除拒绝规则，给出合规放行结论。 |

## CLI Usage / 命令行用法

```bash
python -m src.tool_sandbox_policy --list-tools
python -m src.tool_sandbox_policy --tool evaluate_capabilities --args '{"requested_scopes":["fs:read"],"used_scopes":["fs:read"],"policy":{"allowed_scopes":["fs:read"],"denied_scopes":["proc:spawn"],"max_risk_level":"medium"}}'
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
