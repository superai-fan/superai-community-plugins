# Calendar Room Optimizer / 会议室资源调度优化器

Offline meeting-room and AV resource scheduler built with pure Python 3.12 stdlib (zero network calls).

纯 Python 3.12 标准库实现的离线会议室与音视频设备调度优化工具，零网络调用。

## Features / 核心特性

- **Constraint-aware room bin-packing / 约束装箱分配**: Matches bookings to rooms satisfying attendee capacity, AV equipment, floor preference, and buffer minutes while minimizing wasted seats and gaps.
- **Conflict detection / 冲突检测**: Identifies overlapping reservations on the same room or host, including buffer-window violations.
- **Fragmentation analysis / 碎片空档分析**: Measures utilization rate, unusable short gaps, and largest contiguous free blocks per room.
- **Relocation suggestions / 换房优化建议**: Proposes targeted moves to unblock conflicts or free large conference rooms for bigger groups.
- **Markdown schedule export / 日程表导出**: Generates clean room-by-room schedule summaries.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `assign_rooms` | Pack bookings into eligible rooms honoring capacity, AV, and buffer rules. | 按容量、设备与缓冲间隔约束自动分配会议室。 |
| `detect_room_conflicts` | Detect overlapping room bookings and buffer violations. | 检测同房间预订重叠及缓冲时间冲突。 |
| `analyze_fragmentation` | Compute utilization, gap count, and unusable short slots per room. | 计算各房间利用率、碎片空档数与最长连续空闲。 |
| `suggest_room_relocations` | Recommend moves to resolve conflicts or reclaim oversized rooms. | 给出冲突消解或释放大房间资源的换房建议。 |
| `render_schedule_markdown` | Render a concise Markdown room schedule report. | 输出简洁的 Markdown 会议室日程报告。 |

## CLI Usage / 命令行用法

```text
python src/calendar_room_opt.py --list-tools
python src/calendar_room_opt.py --tool assign_rooms --args '{"rooms":[{"id":"R1","capacity":8,"equipment":["tv"]}],"bookings":[{"id":"B1","start":"09:00","end":"10:00","attendees":4,"equipment":["tv"]}]}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

result = handle_tool(
    "assign_rooms",
    {
        "rooms": [{"id": "R1", "capacity": 8, "equipment": ["tv", "mic"]}],
        "bookings": [{"id": "B1", "start": "09:00", "end": "10:00", "attendees": 6, "equipment": ["tv"]}],
    },
)
print(result["ok"], result["result"]["assigned_count"])
```

## License / 开源协议

MIT License - Copyright (c) 2026 SuperAI Open-Source Community.
