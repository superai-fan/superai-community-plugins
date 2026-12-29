# Status Page Composer & SLA Kit / 状态页通告与 SLA 计算器

Pure-Python 3.12 stdlib incident status-page update composer, SLA uptime/error-budget calculator, and self-contained Markdown/HTML snapshot generator.
纯 Python 3.12 标准库故障状态页通告编排、SLA 可用率与错误预算计算，以及无外链 Markdown/HTML 快照生成工具。

- Homepage: <https://superai.fan/plugins/status-page-composer>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Multi-Stage Incident Updates**: Composes `investigating`, `identified`, `monitoring`, `resolved`, and `scheduled` status updates with stage-transition validation and ETA reminders.
  **多阶段故障通告**：编排调查中、已定位、监控中、已恢复与计划维护通告，校验阶段流转并生成下一轮通告提示。
- **SLA & Error-Budget Math**: Calculates availability percentage, achieved nines, error budget minutes, remaining budget, and burn-rate warnings for custom rolling windows.
  **SLA 与错误预算计算**：计算可用率百分比、达标“几个 9”、错误预算分钟数、剩余额度与消耗速率告警。
- **Component Health Rollup**: Aggregates active incidents into per-component and overall page health statuses.
  **组件健康度汇总**：依据活跃故障汇总各组件及全局服务状态。
- **Offline Markdown & HTML Snapshots**: Renders clean escaped Markdown and self-contained HTML5 snapshots with inline CSS and zero external assets or scripts.
  **离线 Markdown / HTML 快照**：输出转义安全的静态状态页快照，不包含任何外部脚本或资源。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `compose_incident_update` | Compose a structured incident update and append it to an incident timeline. |
| `calculate_sla_uptime` | Compute SLA availability, nines, error budget, and burn rate. |
| `compute_component_health` | Derive component and overall status from active incidents. |
| `render_status_markdown` | Render a Markdown status-page snapshot. |
| `render_status_html` | Render a self-contained static HTML5 status-page snapshot. |

## CLI Usage / 命令行用法

```bash
python -m src.status_page_composer --list-tools
python -m src.status_page_composer --tool calculate_sla_uptime --args '{"downtime_minutes": 18, "window_days": 30, "target_sla_pct": 99.9}'
```

## Python API Example / Python 调用示例

```python
from src.status_page_composer import handle_tool

out = handle_tool("calculate_sla_uptime", {"downtime_minutes": 12.5, "window_days": 30, "target_sla_pct": 99.95})
print(out["ok"], out["result"]["availability_pct"], out["result"]["sla_met"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
