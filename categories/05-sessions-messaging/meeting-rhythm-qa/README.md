# Meeting Rhythm QA / 团队会议负荷体检

Pure Python 3.12 stdlib team calendar and meeting-load health auditor. Computes uninterrupted maker focus blocks, fragmented-hour ratios, meeting density by role (maker vs manager), back-to-back streaks, and concrete rebalance recommendations.

纯 Python 3.12 标准库实现的团队日历与会议负荷健康度体检插件。评估创造者最长连续专注块、碎片时间比例、按角色统计的会议密度、背靠背连续会议风险与排期调优建议。

## Features / 功能特性

- **Maker Focus Block Audit / 专注块评估**: Measures longest uninterrupted work block, qualifying deep-work blocks (>= 90m), and fragmented hours.
- **Role-Based Density / 分角色会议密度**: Checks maker vs manager/lead meeting ratios against distinct healthy budgets.
- **Back-to-Back Streak Detection / 连轴转风险**: Flags consecutive meetings with <= 5 min breather stretching past fatigue thresholds.
- **Rebalance Recommendations / 调优建议生成**: Pinpoints heavy days, noon/late encroachments, and proposes concrete quiet-block shifts.
- **Health Report Rendering / 报告渲染**: Outputs Markdown tables or JSON summaries.

## Tools / 工具列表

| Tool | Description / 说明 |
| --- | --- |
| `audit_maker_blocks` | Compute longest uninterrupted block and fragmented ratio / 计算最长连续专注块与碎片比 |
| `compute_role_density` | Compare meeting load against role-specific targets / 按角色对比会议负荷密度 |
| `detect_meeting_streaks` | Flag back-to-back fatigue streaks and lunch overlaps / 检测背靠背连轴转与午休挤占 |
| `suggest_rebalance_tips` | Emit prioritized schedule rebalancing suggestions / 生成排期优化建议 |
| `render_rhythm_report` | Render Markdown or JSON team meeting-load report / 输出 Markdown 或 JSON 报告 |

## CLI Usage / 命令行用法

```bash
python -m src.meeting_rhythm_qa --list-tools
python -m src.meeting_rhythm_qa --tool audit_maker_blocks --args '{"events":[{"start":"09:30","end":"10:30"},{"start":"14:00","end":"15:00"}]}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

out = handle_tool(
    "compute_role_density",
    {
        "members": [
            {"name": "Alice", "role": "engineer", "weekly_meeting_hours": 18},
            {"name": "Bob", "role": "manager", "weekly_meeting_hours": 24},
        ]
    },
)
print(out["result"]["overloaded_count"], out["result"]["by_role"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
