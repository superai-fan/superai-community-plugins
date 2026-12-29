# SLA & Escalation Engine / SLA 计时与升级策略引擎

Pure-Python 3.12 stdlib SLA/SLO business-hour countdown calculator, threshold evaluator, multi-tier escalation router, and backlog compliance simulator.
纯 Python 3.12 标准库 SLA/SLO 工作时间倒计时、阈值评估、多级升级路由与工单合规率模拟引擎。

- Homepage: <https://superai.fan/plugins/sla-escalation-eng>
- License: MIT

## Features / 核心功能

- **Business-Hour & 24x7 Deadlines**: Calculates SLA deadlines and elapsed minutes using weekday windows, holiday exclusions, and `24x7` mode.
  **工作时间与 7x24 计时**：支持工作日时间窗、节假日排除与 7x24 模式的截止时间与已耗分钟计算。
- **Threshold & Breach Evaluation**: Evaluates tickets with optional paused minutes into `met`, `ok`, `warning`, `critical`, or `breached` states.
  **阈值与违约判定**：支持挂起时长抵扣，准确判定达标、正常、预警、严重与违约状态。
- **Multi-Tier Escalation Routing**: Maps consumed SLA percentages to escalation tiers, active notification targets, and next-tier countdowns.
  **多级升级路由**：根据 SLA 消耗比例触发对应升级等级与下一级倒计时。
- **Backlog Compliance & Policy Audit**: Computes per-severity compliance rates, urgent triage rankings, and detects policy configuration gaps.
  **积压合规率与策略审计**：输出分级别达标率、紧急排序并检查策略配置缺陷。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `compute_sla_deadline` | Compute an SLA deadline under 24x7 or business-hours calendars. |
| `evaluate_ticket_sla` | Evaluate elapsed time, remaining countdown, and breach status for a ticket. |
| `route_escalations` | Determine triggered escalation tiers and next-tier countdown for a ticket. |
| `simulate_backlog_compliance` | Compute compliance rates and urgency-sorted triage queue for a ticket backlog. |
| `audit_sla_policy` | Audit an SLA and escalation policy for gaps and misconfigurations. |

## CLI Usage / 命令行用法

```bash
python -m src.sla_escalation_eng --list-tools
python -m src.sla_escalation_eng --tool compute_sla_deadline --args '{"start_iso": "2026-06-01T16:00:00+00:00", "target_minutes": 180, "mode": "business_hours"}'
```

## Python API Example / Python 调用示例

```python
from src.sla_escalation_eng import handle_tool

out = handle_tool(
    "compute_sla_deadline",
    {"start_iso": "2026-06-01T09:00:00+00:00", "target_minutes": 240, "mode": "business_hours"},
)
print(out["ok"], out["result"]["deadline_iso"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
