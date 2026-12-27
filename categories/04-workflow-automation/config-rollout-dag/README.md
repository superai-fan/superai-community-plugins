# Config Rollout Ring Planner / 多环配置灰度发布规划器

Pure-Python 3.12 stdlib multi-ring/multi-region phased config deployment planner with DAG validation, soak timelines, blast-radius caps, and auto-halt checks.
纯 Python 3.12 标准库多环/多区域分阶段配置发布规划器，支持依赖校验、浸泡时间线、爆炸半径上限与自动中止评估。

- Homepage: <https://superai.fan/plugins/config-rollout-dag>
- License: MIT

## Features / 核心功能

- **Ring DAG Validation**: Checks duplicate IDs, missing dependencies, circular graphs, and invalid traffic/soak values.
  **发布环 DAG 校验**：检查重复环 ID、缺失依赖、循环依赖与非法流量/浸泡期配置。
- **Wave & Soak Timeline**: Builds topological deployment waves with start/end minutes and critical path duration.
  **波次与浸泡时间线**：按拓扑顺序输出各环起止时间与关键路径总时长。
- **Blast-Radius Enforcement**: Flags oversized single rings or waves exceeding per-wave exposure ceilings.
  **爆炸半径上限检查**：拦截单环或并行波次流量占比超限风险。
- **Auto-Halt Evaluator & Plan Export**: Evaluates observed ring metrics into `proceed` or `halt_and_rollback` and exports a Markdown rollout plan.
  **自动中止评估与方案导出**：根据监控指标判定放行或回滚并导出发布清单 Markdown。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `validate_rollout_dag` | Validate deployment ring IDs, dependencies, cycles, and traffic shares. |
| `build_rollout_timeline` | Compute topological waves, soak schedule, and critical path duration. |
| `check_blast_radius` | Enforce per-ring and per-wave traffic exposure caps. |
| `evaluate_auto_halt` | Evaluate observed ring metrics against auto-halt thresholds. |
| `export_rollout_plan` | Render a complete phased rollout plan in JSON and Markdown. |

## CLI Usage / 命令行用法

```bash
python -m src.config_rollout_dag --list-tools
python -m src.config_rollout_dag --tool build_rollout_timeline --args '{"rings": [{"id": "canary", "traffic_pct": 5, "soak_min": 30}, {"id": "prod", "traffic_pct": 95, "soak_min": 60, "depends_on": ["canary"]}]}'
```

## Python API Example / Python 调用示例

```python
from src.config_rollout_dag import handle_tool

rings = [
    {"id": "r0", "traffic_pct": 5, "soak_min": 30},
    {"id": "r1", "traffic_pct": 25, "soak_min": 60, "depends_on": ["r0"]},
    {"id": "r2", "traffic_pct": 70, "soak_min": 60, "depends_on": ["r1"]},
]
out = handle_tool("build_rollout_timeline", {"rings": rings})
print(out["ok"], out["result"]["total_duration_min"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
