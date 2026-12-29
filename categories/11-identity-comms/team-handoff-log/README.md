# Team Handoff Log Tracker / 班次交接清单与SLA跟踪器

Offline shift-handoff checklist and acknowledgment SLA tracker built with pure Python 3.12 stdlib (zero network calls).

纯 Python 3.12 标准库实现的离线班次交接清单与告警确认 SLA 跟踪工具，零网络调用。

## Features / 核心特性

- **Checklist completeness validation / 交接清单校验**: Verifies outgoing/incoming owners, timestamps, active incidents, open follow-ups, and runbook links.
- **Acknowledgment SLA tracking / 确认 SLA 跟踪**: Computes handover acknowledgment lag, flags unacked entries, and reports p95/mean response minutes.
- **Recurring issue detection / 重复问题识别**: Clusters repeated alert signatures or incident tags across consecutive shifts.
- **Readiness scoring / 接班就绪度评分**: Scores each shift transition out of 100 based on completeness, ack speed, unacked alerts, and open blockers.
- **Markdown log export / 日志导出**: Produces concise shift transition summaries ready for team channels.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `validate_handoff_log` | Validate shift-handoff entries for required fields, owners, and checklist items. | 校验交接记录的必填字段、责任人与检查清单项。 |
| `track_ack_sla` | Measure acknowledgment lag, unacked alerts, and SLA breach counts. | 统计确认延迟、未确认告警及 SLA 违约数量。 |
| `detect_recurring_issues` | Identify alert keys or incident tags repeating across multiple handoffs. | 识别在多次交接中重复出现的告警或问题标签。 |
| `score_handoff_readiness` | Compute a 0-100 readiness score and blockers for a shift transition. | 计算班次交接的 0-100 就绪度评分与阻塞项。 |
| `render_handoff_markdown` | Export a formatted Markdown handoff summary and SLA scorecard. | 导出格式化的 Markdown 交接汇总与 SLA 评分卡。 |

## CLI Usage / 命令行用法

```text
python src/team_handoff_log.py --list-tools
python src/team_handoff_log.py --tool track_ack_sla --args '{"entries":[{"id":"H1","handoff_min":0,"ack_min":8,"severity":"sev2"}]}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

result = handle_tool(
    "track_ack_sla",
    {"entries": [{"id": "H1", "handoff_min": 0, "ack_min": 8, "severity": "sev2"}]},
)
print(result["ok"], result["result"]["breach_count"])
```

## License / 开源协议

MIT License - Copyright (c) 2026 SuperAI Open-Source Community.
