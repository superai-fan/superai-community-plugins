# Action Sync Diff / 会议行动项追踪与差异对比器

Pure-Python 3.12 stdlib sequential meeting action-item differ, overdue/stalled detector, and completion-velocity tracker.
纯 Python 3.12 标准库多次会议行动项快照对比、逾期/停滞检测与完成速率追踪插件。

- Homepage: <https://superai.fan/plugins/action-sync-diff>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Cross-Sync Task Matching**: Matches carried-over action items across meeting snapshots by explicit ID or bilingual token/CJK-bigram Jaccard similarity.
  **跨会议任务匹配**：按显式 ID 或双语词/中文二元组相似度关联延续行动项。
- **Evolution Detection**: Flags `completed`, `added`, `dropped`, `carried_over`, `reassigned`, `due_slipped`, and `overdue` tasks.
  **状态演变识别**：识别完成、新增、取消、延续、改派、顺延及逾期任务。
- **Stalled-Item & Velocity Analytics**: Tracks multi-sync carry-over streaks, completion rate, net backlog delta, and per-owner load across a series of snapshots.
  **停滞项与速率分析**：统计连续未完成次数、完成率与净积压变化。
- **Follow-Up Brief Rendering**: Exports crisp Markdown or JSON follow-up briefs ready for the next sync.
  **跟进简报输出**：渲染可直接用于下次会议的 Markdown 或 JSON 跟进摘要。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `diff_action_snapshots` | Compare previous and current action-item snapshots across all status transitions. |
| `detect_overdue_and_stalled` | Flag overdue items against `as_of_date` and stalled tasks across snapshots. |
| `compute_completion_velocity` | Compute completion rate, throughput, and backlog delta across sequential syncs. |
| `summarize_owner_load` | Break down open, overdue, and completed action counts per owner. |
| `render_followup_brief` | Render a diff result into a Markdown or JSON follow-up brief. |

## CLI Usage / 命令行用法

```bash
python -m src.action_sync_diff --list-tools
python -m src.action_sync_diff --tool diff_action_snapshots --args '{"previous": [{"id": "A1", "text": "Ship API docs", "owner": "Bob", "due_date": "2026-05-05"}], "current": [{"id": "A1", "text": "Ship API docs", "owner": "Bob", "due_date": "2026-05-05", "status": "done"}], "as_of_date": "2026-05-06"}'
```

## Python API Example / Python 调用示例

```python
from src.action_sync_diff import handle_tool

out = handle_tool(
    "diff_action_snapshots",
    {
        "previous": [{"id": "T1", "text": "Verify canary alerts", "owner": "Alice", "due_date": "2026-05-04"}],
        "current": [{"id": "T1", "text": "Verify canary alerts", "owner": "Carol", "due_date": "2026-05-10"}],
        "as_of_date": "2026-05-06",
    },
)
print(out["ok"], out["result"]["counts"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
