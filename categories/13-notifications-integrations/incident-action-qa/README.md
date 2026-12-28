# Postmortem Action-Item Tracking & SLA QA / 复盘改进项闭环率与逾期追踪审计器

`superai-incident-action-qa` is a pure Python 3.12 stdlib MCP plugin that audits postmortem action-item ledgers for missing owners, overdue P0/P1 remediations, closure-rate KPIs, and repeat-incident root-cause clusters.

`superai-incident-action-qa` 是一个纯 Python 3.12 标准库、零外部依赖的 MCP 插件，用于审计故障复盘改进项闭环率、逾期 P0/P1 任务、无主项与重复故障标签。

## MCP Tools / 工具列表

| Tool | Description |
| --- | --- |
| `audit_action_ledger` | Flags missing owners, missing due dates, overdue open items, and late-closed SLA breaches. |
| `compute_closure_kpis` | Calculates closure rate, on-time rate, median cycle days, and per-priority breakdown. |
| `detect_repeat_root_causes` | Groups action items by root-cause tags to highlight recurring incident themes with open debt. |
| `render_action_review_md` | Generates a Markdown postmortem action-item health digest for weekly SRE reviews. |

## CLI Usage / 命令行用法

```bash
python -m src.incident_action_qa --list-tools
python -m src.incident_action_qa --tool audit_action_ledger --args '{"as_of_date":"2026-10-15","items":[{"id":"AI-1","incident_id":"INC-10","priority":"p0","status":"open","owner":"alice","created_date":"2026-10-01","due_date":"2026-10-08"}]}'
```

## Zero-Trust Guarantee / 零信任声明

- 100% Python 3.12 standard library (`collections`, `datetime`, `json`, `argparse`, `statistics`, `sys`, `typing`).
- Zero network calls, zero file writes, zero external dependencies.
