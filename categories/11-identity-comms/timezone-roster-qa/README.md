# Follow-the-Sun Roster QA / 跨时区日不落交接分析器

Pure-Python 3.12 stdlib analyzer for follow-the-sun distributed team overlap matrices, handoff lag gaps, inconvenient-hour equity, and regional holiday collisions.
纯 Python 3.12 标准库分布式团队日不落交接重叠矩阵、空窗延迟、非舒适时段公平性及区域节假日冲突分析工具。

- Homepage: <https://superai.fan/plugins/timezone-roster-qa>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Working-Hour Overlap Matrix**: Computes pairwise UTC working-hour overlaps across regional hubs using stdlib `zoneinfo` and flags isolated hubs.
  **办公时间重叠矩阵**：计算各区域中心两两重叠小时数并标记孤立中心。
- **Handoff Gap & Lag Audit**: Evaluates the 24-hour relay for uncovered gaps and measures handoff overlap buffers.
  **交接空窗与缓冲审计**：识别 24 小时接力中的无人覆盖盲区。
- **Inconvenient-Hour Equity**: Counts early-morning and late-evening meeting burdens per attendee and computes fairness dispersion (CV).
  **非舒适时段公平性**：统计早/晚非舒适时段负担并量化公平度。
- **Regional Holiday Collisions**: Flags release/handoff dates overlapping regional holidays and identifies remaining active coverage hubs.
  **区域节假日冲突预警**：检测节假日重叠并评估剩余值守风险。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `compute_overlap_matrix` | Compute pairwise working-hour overlap matrix across regional hubs. |
| `audit_handoff_lag` | Detect uncovered 24h relay gaps and handoff overlap buffers. |
| `measure_inconvenient_equity` | Measure early/late inconvenient-hour burden equity across attendees. |
| `detect_holiday_collisions` | Detect regional holiday collisions and coverage risk for a target date. |
| `suggest_follow_the_sun_rotation` | Output an ordered follow-the-sun baton sequence with UTC windows. |

## CLI Usage / 命令行用法

```bash
python -m src.timezone_roster_qa --list-tools
python -m src.timezone_roster_qa --tool compute_overlap_matrix --args '{"regions": [{"name": "APAC", "timezone": "UTC+08:00"}, {"name": "EMEA", "timezone": "UTC"}]}'
```

## Python API Example / Python 调用示例

```python
from src.timezone_roster_qa import handle_tool

regions = [{"name": "APAC", "timezone": "UTC+08:00"}, {"name": "EMEA", "timezone": "UTC"}]
out = handle_tool("compute_overlap_matrix", {"regions": regions})
print(out["ok"], out["result"]["matrix"]["APAC"]["EMEA"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
