# Matrix Job & Shard Planner / 构建矩阵与分片调度规划器

Pure-Python 3.12 stdlib CI/automation build-matrix expander, LPT shard balancer, concurrency simulator, and topological wave DAG planner.
纯 Python 3.12 标准库 CI/自动化构建矩阵展开、LPT 分片均衡、并发仿真与拓扑执行波次规划器。

- Homepage: <https://superai.fan/plugins/matrix-job-planner>
- License: MIT

## Features / 核心功能

- **Matrix Expansion**: Computes Cartesian products across dimensions, applies `exclude` filters and `include` augment/append rules, and tracks excluded counts.
  **矩阵展开**：计算多维笛卡尔积，支持 `exclude` 排除与 `include` 增强或追加规则。
- **Duration-Balanced Sharding**: Uses Longest Processing Time first (LPT) greedy packing to balance job loads across shards and report skew and makespan.
  **时长均衡分片**：采用 LPT 贪心装箱算法均衡分片时长并计算偏斜率与完工时间。
- **Concurrency & Fail-Fast Simulation**: Simulates `max_parallel`, `fail_fast` cancellations, and dependency-aware timelines with runner-seconds accounting.
  **并发与快速失败仿真**：模拟最大并发、fail-fast 取消传播与依赖时间线统计。
- **Execution Wave DAG**: Builds topological execution waves via Kahn's algorithm, detects cycles or missing dependencies, and calculates critical path duration.
  **执行波次 DAG**：基于 Kahn 拓扑排序生成并行波次、检测环依赖与关键路径时长。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `expand_matrix` | Expand matrix dimensions with `include` and `exclude` rules. |
| `pack_shards` | Balance jobs across N shards using LPT greedy packing. |
| `simulate_execution` | Simulate `max_parallel`, `fail_fast`, and dependency-aware runs. |
| `build_wave_dag` | Compute topological execution waves and critical path duration. |
| `optimize_matrix_plan` | Expand, shard, and estimate cost/wall-clock metrics in one call. |

## CLI Usage / 命令行用法

```bash
python -m src.matrix_job_planner --list-tools
python -m src.matrix_job_planner --tool expand_matrix --args '{"matrix": {"os": ["linux", "macos"], "py": ["3.11", "3.12"]}, "exclude": [{"os": "macos", "py": "3.11"}]}'
```

## Python API Example / Python 调用示例

```python
from src.matrix_job_planner import handle_tool

out = handle_tool(
    "pack_shards",
    {"jobs": [{"id": "a", "duration_sec": 60}, {"id": "b", "duration_sec": 40}, {"id": "c", "duration_sec": 30}], "shard_count": 2},
)
print(out["ok"], out["result"]["makespan_sec"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
