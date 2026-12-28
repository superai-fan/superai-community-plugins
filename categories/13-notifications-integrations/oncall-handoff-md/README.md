# Weekly On-Call Summary & Escalation Doc / 周度值班汇总与升级复盘简报生成器

`superai-oncall-handoff-md` is a pure Python 3.12 stdlib MCP plugin that compiles weekly paging logs, escalation events, silenced alert rules, and carryover risks into bilingual executive and engineer handoff briefings.

`superai-oncall-handoff-md` 是一个纯 Python 3.12 标准库、零外部依赖的 MCP 插件，用于汇总周度值班告警日志、升级事件、静默规则与遗留风险并生成双语交接简报。

## MCP Tools / 工具列表

| Tool | Description |
| --- | --- |
| `compute_shift_metrics` | Aggregates total pages, off-hours share, escalation rate, MTTA, and noisy services. |
| `build_carryover_checklist` | Prioritizes unresolved incidents, expiring silences, and follow-up tasks for the incoming responder. |
| `render_engineer_handoff_md` | Renders a detailed bilingual Markdown shift handoff packet for the incoming on-call engineer. |
| `render_executive_digest_md` | Generates a concise executive reliability digest highlighting SLA posture and burnout flags. |

## CLI Usage / 命令行用法

```bash
python -m src.oncall_handoff_md --list-tools
python -m src.oncall_handoff_md --tool compute_shift_metrics --args '{"pages":[{"id":"p1","service":"auth","severity":"sev1","off_hours":true,"escalated":true,"ack_minutes":4}]}'
```

## Zero-Trust Guarantee / 零信任声明

- 100% Python 3.12 standard library (`collections`, `json`, `argparse`, `statistics`, `sys`, `typing`).
- Zero network calls, zero file writes, zero external dependencies.
