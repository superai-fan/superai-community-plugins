# Meeting Agenda Generator / 会议议程与超时模拟器

Pure-Python 3.12 stdlib time-boxed meeting agenda builder, invariant checker, slot rebalancer, and overrun risk simulator.
纯 Python 3.12 标准库时间盒会议议程生成、约束校验、时段重平衡与超时风险模拟插件。

- Homepage: <https://superai.fan/plugins/meeting-agenda-gen>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Time-Boxed Scheduling**: Allocates start/end clock times (`HH:MM`) for each topic plus wrap-up buffer inside total meeting duration.
  **时间盒排期**：按会议总时长自动计算各议题起止时间并预留收尾缓冲。
- **Invariant Validation**: Flags missing owners, missing goals, missing pre-reads for deep dives (>10 min), overruns, and owner overload.
  **约束校验**：检查负责人、目标、长议题预读材料、超时及发言负载不均衡。
- **Priority Slot Rebalancing**: Scales flexible slots by priority weights while honoring locked items and reporting deferred overflow topics.
  **优先级重平衡**：保留锁定议题，按优先级压缩弹性时长并列出延期项。
- **Overrun Simulation & Export**: Simulates deterministic overrun risk and exports Markdown agendas with follow-up stubs.
  **超时模拟与导出**：模拟超时概率与风险议题，并导出含跟进模板的 Markdown 议程。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `build_meeting_agenda` | Build a scheduled time-boxed agenda and compute readiness checks. |
| `validate_agenda_invariants` | Validate owner, goal, pre-read, duration, and balance invariants. |
| `rebalance_agenda_slots` | Rebalance topic durations to fit strictly inside total meeting budget. |
| `simulate_meeting_overrun` | Estimate projected end time, overrun probability, and riskiest topics. |
| `export_agenda_markdown` | Render Markdown agenda with timing table, pre-reads, and follow-up stub. |

## CLI Usage / 命令行用法

```bash
python -m src.meeting_agenda_gen --list-tools
python -m src.meeting_agenda_gen --tool build_meeting_agenda --args '{"title": "Sprint Review", "total_minutes": 45, "topics": [{"title": "Demo", "minutes": 20, "owner": "Alice", "goal": "Approve MVP"}]}'
```

## Python API Example / Python 调用示例

```python
from src.meeting_agenda_gen import handle_tool

out = handle_tool(
    "rebalance_agenda_slots",
    {
        "total_minutes": 45,
        "buffer_minutes": 5,
        "topics": [
            {"title": "Metrics", "minutes": 20, "priority": "high"},
            {"title": "Backlog", "minutes": 30, "priority": "medium"},
            {"title": "Notes", "minutes": 15, "priority": "low"},
        ],
    },
)
print(out["ok"], out["result"]["allocated_minutes"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
