# Timeline & Gantt SVG Forge / 项目甘特图与时间轴 SVG 生成器

Pure-Python 3.12 stdlib project schedule validator and accessible dark/light SVG Gantt chart generator with zero external dependencies and zero network calls.
纯 Python 3.12 标准库项目排期校验与无障碍甘特图 SVG 生成插件，零外部依赖、零网络调用。

- Homepage: <https://superai.fan/plugins/timeline-gantt-svg>
- License: MIT

## Features / 核心功能

- **Schedule & Dependency Validation**: Parses ISO-8601 dates, detects missing dependency IDs, dependency ordering violations, and overlapping tasks within the same group.
  **排期与依赖校验**：解析 ISO 日期，检测缺失依赖、先后顺序冲突及同组任务重叠。
- **Accessible SVG Gantt Charts**: Renders grouped swimlanes, progress fills, dependency connectors, milestone diamonds, optional `today` line, `<title>` tooltips, and ARIA metadata.
  **无障碍甘特图 SVG**：输出分组泳道、进度填充、依赖连线、里程碑菱形、今日标记线与 ARIA 属性。
- **Schedule Shifting & CSV Export**: Shifts selected tasks forward/backward and exports tabular CSV summaries.
  **日程平移与 CSV 导出**：支持按天数平移排期并导出 CSV 摘要。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `validate_schedule` | Validate task dates, dependency violations, and same-group overlaps. |
| `compute_summary` | Compute schedule span, weighted progress, milestones, and group totals. |
| `render_gantt_svg` | Render an accessible dark/light SVG Gantt chart with dependencies and today marker. |
| `shift_schedule` | Shift all or selected task dates by `delta_days` and re-validate. |
| `export_schedule_csv` | Export schedule tasks and durations as RFC 4180 CSV text. |

## CLI Usage / 命令行用法

```bash
python -m src.timeline_gantt_svg --list-tools
python -m src.timeline_gantt_svg --tool compute_summary --args '{"tasks":[{"id":"t1","name":"Design","start":"2026-01-01","end":"2026-01-05","progress":100}]}'
```

## Python API Example / Python 调用示例

```python
from src.timeline_gantt_svg import handle_tool

out = handle_tool("render_gantt_svg", {
    "tasks": [
        {"id": "a", "name": "Spec", "start": "2026-02-01", "end": "2026-02-04", "progress": 100},
        {"id": "b", "name": "Build", "start": "2026-02-05", "end": "2026-02-12", "depends_on": ["a"], "progress": 50},
    ],
    "today": "2026-02-08",
})
print(out["ok"], len(out["result"]["svg"]))
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
