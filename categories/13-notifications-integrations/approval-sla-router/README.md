# Multi-Stage Approval & Escalation Router (`superai-approval-sla-router`)

Pure Python 3.12 standard-library workflow router for multi-stage approval DAGs. Supports quorum rules, cycle-safe out-of-office (OOO) delegations, SLA timeout escalations, audit trails, and reminder notification payloads using RFC 2606 links only.

基于 Python 3.12 纯标准库的多级审批流与超时催办路由器，支持审批 DAG 法定人数判定、防环代理委派解析、SLA 超时升级、完整审计轨迹与催办通知载荷生成。

## MCP Tools / 工具清单

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `resolve_delegations` | Resolve out-of-office delegation chains safely with cycle detection | 解析休假代理委派链并检测循环代理 |
| `evaluate_approval_dag` | Evaluate a multi-stage approval DAG with quorum, delegation, and audit trail | 评估多级审批 DAG 状态、法定人数、委派与审计轨迹 |
| `plan_timeout_escalations` | Identify overdue or due-soon stages and route escalations to backup owners | 识别已超时或临期审批节点并规划升级催办目标 |
| `build_reminder_payloads` | Generate actionable reminder notification payloads with RFC 2606 links | 生成带 RFC 2606 深链与紧急度的审批催办通知载荷 |

## CLI Usage / 命令行用法

```bash
python -m src.approval_sla_router --list-tools

python -m src.approval_sla_router --tool evaluate_approval_dag --args '{"request_id":"CHG-2026-11","title":"Prod DB schema change","requested_at":"2026-06-22T08:00:00Z","now":"2026-06-22T12:00:00Z","stages":[{"id":"peer","approvers":["alice","bob"],"quorum":1,"sla_hours":2}]}'
```

## License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
