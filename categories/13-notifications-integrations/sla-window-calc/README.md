# Business-Hours & Holiday SLA Clock Engine / 工作日节假日 SLA 计时与超时计算引擎

`superai-sla-window-calc` is a pure Python 3.12 stdlib MCP plugin that calculates elapsed business-hours SLA time across fixed-offset timezone schedules, custom holiday dates, and ticket pause intervals. It projects exact SLA due timestamps and evaluates batches of tickets for breach status.

`superai-sla-window-calc` 是一个纯 Python 3.12 标准库、零外部依赖的 MCP 插件，用于按工作日历、节假日和暂停窗口精确计算 SLA 有效时长并评估违约风险。

## MCP Tools / 工具列表

| Tool | Description |
| --- | --- |
| `compute_business_elapsed` | Calculates elapsed business minutes between two timestamps excluding weekends, holidays, and pauses. |
| `project_sla_deadline` | Projects the exact UTC deadline timestamp given a start time and SLA target minutes. |
| `evaluate_ticket_sla` | Audits a ticket's SLA utilization percentage, breach status, and remaining business buffer. |
| `summarize_sla_batch` | Aggregates SLA compliance KPIs across multiple tickets with priority breakdowns. |

## CLI Usage / 命令行用法

```bash
python -m src.sla_window_calc --list-tools
python -m src.sla_window_calc --tool compute_business_elapsed --args '{"start":"2026-10-05T09:00:00Z","end":"2026-10-05T17:00:00Z","schedule":{"utc_offset_hours":0,"work_start":"09:00","work_end":"17:00","workdays":[0,1,2,3,4]}}'
```

## Zero-Trust Guarantee / 零信任声明

- 100% Python 3.12 standard library (`datetime`, `json`, `argparse`, `sys`, `typing`).
- Zero network calls, zero file writes, zero external dependencies.
