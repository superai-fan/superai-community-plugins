# Thread SLA Tracker / 会话响应 SLA 追踪器

Pure-Python 3.12 stdlib conversation SLA elapsed-time calculator, countdown checker, and team scorecard generator with business-hour and pause-window support.
纯 Python 3.12 标准库会话首响、下一次回复与解决 SLA 耗时计算、工作时间日历与团队评分卡插件。

- Homepage: <https://superai.fan/plugins/thread-sla-tracker>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **24x7 & Business-Hour Clocks**: Calculates elapsed minutes between ISO timestamps honoring working days, daily hours, holiday dates, and explicit pause windows.
  **双模式计时日历**：支持 7x24 与工作日时段计时，自动剔除周末、节假日与暂停窗口。
- **First-Response, Next-Reply & Resolution**: Measures all three core conversation SLA milestones and tracks remaining countdown budgets.
  **三类核心里程碑**：核算首响、下一次回复及关闭解决耗时与剩余倒计时。
- **At-Risk & Breach Flagging**: Classifies each thread as `met`, `ok`, `at_risk`, or `breached` using configurable warning thresholds.
  **预警与违约标记**：按预警比例区分正常、临近超时、已违约与已达成状态。
- **Team SLA Scorecard & Report**: Aggregates compliance percentages, breach counts, and averages across queues in Markdown or JSON.
  **团队 SLA 评分卡**：按批统计达成率与平均响应时长，输出 Markdown 或 JSON 报告。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `calc_elapsed_minutes` | Compute elapsed 24x7 or business-hour minutes minus optional pause windows. |
| `evaluate_thread_sla` | Evaluate first-response, next-reply, and resolution SLA status and countdowns. |
| `flag_at_risk_threads` | Scan active threads and rank breached and at-risk items by time remaining. |
| `compute_team_sla_scorecard` | Aggregate team compliance rate, breach totals, and mean elapsed times. |
| `render_sla_report` | Format a team SLA scorecard or risk queue as Markdown or JSON. |

## CLI Usage / 命令行用法

```bash
python -m src.thread_sla_tracker --list-tools
python -m src.thread_sla_tracker --tool calc_elapsed_minutes --args '{"start": "2026-05-04T09:00:00Z", "end": "2026-05-04T11:30:00Z"}'
```

## Python API Example / Python 调用示例

```python
from src.thread_sla_tracker import handle_tool

out = handle_tool(
    "evaluate_thread_sla",
    {
        "thread": {
            "id": "T-101",
            "created_at": "2026-05-04T09:00:00Z",
            "first_reply_at": "2026-05-04T09:20:00Z",
        },
        "now": "2026-05-04T10:00:00Z",
        "policy": {"first_response_min": 30, "resolution_min": 240},
    },
)
print(out["ok"], out["result"]["overall_status"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
