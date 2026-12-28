# SVG PERT/CPM Network / SVG 关键路径依赖网络图

Pure-Python PERT/CPM critical-path dependency network diagram SVG generator with zero network calls and zero third-party dependencies.
纯 Python PERT/CPM 关键路径依赖网络图 SVG 生成插件，零网络请求、零第三方依赖。

## Features / 功能特性

- **CPM Forward/Backward Pass / 正反向时间求解**: Computes `ES`, `EF`, `LS`, `LF`, total `slack`, critical-path flags, topological column level, and total project makespan.
- **DAG Integrity Checks / 有向无环图校验**: Detects cycles, missing predecessor references, isolated nodes, and duplicate IDs.
- **Delay Impact Simulation / 延期模拟**: Evaluates how adding `delay` days to any task impacts final makespan and newly critical tasks.
- **Accessible SVG / 无障碍 SVG**: Renders topological columns of ES/EF/LS/LF/Slack node boxes, arrowhead dependency edges, critical-path highlighting, and `<title>` tooltips in `light`/`dark` themes.
- **Markdown Export / Markdown 导出**: Produces a tidy CPM schedule summary table.

## Tools / 工具列表

| Tool | Description / 说明 |
| --- | --- |
| `compute_cpm_schedule` | Run forward/backward CPM pass for ES/EF/LS/LF/slack. / 执行正反向求解 ES/EF/LS/LF 与浮动时间。 |
| `detect_cycle_and_orphans` | Check DAG for cycles, missing predecessors, and isolated tasks. / 检测环依赖、缺失前置任务与孤立节点。 |
| `simulate_task_delay` | Simulate adding delay to one task and report makespan shift. / 模拟单任务延期对总工期与关键路径的影响。 |
| `render_pert_svg` | Render accessible dark/light PERT/CPM network SVG. / 渲染明暗主题无障碍 PERT/CPM 网络图 SVG。 |
| `export_cpm_markdown` | Export CPM schedule metrics as a Markdown table. / 导出 CPM 进度表 Markdown。 |

## CLI Usage / 命令行用法

```bash
python -m src.svg_gantt_deps --list-tools
python -m src.svg_gantt_deps --tool compute_cpm_schedule --args '{"tasks":[{"id":"T1","name":"Spec","duration":3},{"id":"T2","name":"Build","duration":5,"depends_on":["T1"]}]}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

tasks = [
    {"id": "T1", "name": "Spec", "duration": 3},
    {"id": "T2", "name": "Core", "duration": 6, "depends_on": ["T1"]},
    {"id": "T3", "name": "Docs", "duration": 2, "depends_on": ["T1"]},
    {"id": "T4", "name": "Ship", "duration": 1, "depends_on": ["T2", "T3"]},
]
result = handle_tool("render_pert_svg", {"tasks": tasks, "title": "Launch CPM", "theme": "dark"})
assert result["ok"] is True
svg_markup = result["result"]["svg"]
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
