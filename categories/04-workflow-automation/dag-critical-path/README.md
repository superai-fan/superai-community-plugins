# DAG Critical Path Analyzer / 工作流关键路径与松弛分析器

Pure-Python 3.12 stdlib workflow DAG PERT/CPM critical-path, float/slack, completion-probability, and crashing-tradeoff analyzer.
纯 Python 3.12 标准库工作流 DAG 的 PERT/CPM 关键路径、松弛时间、完工概率与工期压缩分析插件。

- Homepage: <https://superai.fan/plugins/dag-critical-path>
- License: MIT

## Features / 核心功能

- **CPM Schedule & Slack**: Computes `ES`, `EF`, `LS`, `LF`, `total_slack`, `free_slack`, and critical path node sequences with cycle rejection.
  **CPM 排期与松弛计算**：计算最早/最晚起止、总松弛与自由松弛并自动拦截环依赖。
- **PERT Uncertainty Modeling**: Uses `(O + 4M + P) / 6` expected duration and critical-path variance with normal-CDF deadline completion probability.
  **PERT 不确定性评估**：基于三点估算计算期望工期、关键路径方差及目标截止日期达标概率。
- **Cost-Optimal Crashing Advisor**: Ranks critical tasks by cost per unit time saved and simulates iterative crashing toward a target duration.
  **成本最优工期压缩**：按单位提速成本排序关键任务并逐步仿真压缩至目标工期。
- **Schedule Health Report**: Flags zero-slack bottlenecks and near-critical tasks within a configurable slack threshold.
  **排期风险报告**：标出零松弛瓶颈与接近关键路径的高风险任务。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `validate_dag` | Validate task IDs, dependencies, and detect cycles or invalid PERT bounds. |
| `compute_cpm` | Compute ES/EF/LS/LF, total/free slack, and critical path nodes. |
| `compute_pert` | Compute PERT expected durations, variance, and deadline probability. |
| `suggest_crashing` | Simulate iterative cost-ranked crashing on critical-path tasks. |
| `export_schedule_report` | Emit CPM summary, bottlenecks, and near-critical task report. |

## CLI Usage / 命令行用法

```bash
python -m src.dag_critical_path --list-tools
python -m src.dag_critical_path --tool compute_cpm --args '{"tasks": [{"id": "a", "duration": 3}, {"id": "b", "duration": 5, "depends_on": ["a"]}]}'
```

## Python API Example / Python 调用示例

```python
from src.dag_critical_path import handle_tool

tasks = [
    {"id": "spec", "duration": 2},
    {"id": "dev", "duration": 6, "depends_on": ["spec"]},
    {"id": "qa", "duration": 3, "depends_on": ["dev"]},
]
out = handle_tool("compute_cpm", {"tasks": tasks})
print(out["ok"], out["result"]["project_duration"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
