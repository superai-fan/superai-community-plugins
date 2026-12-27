# Bin-Pack Load Scheduler / 多维装箱与节点调度规划器

Pure-Python 3.12 stdlib 1D and 2D CPU/RAM bin-packing scheduler supporting FFD, BFD, and WFD heuristics, fragmentation stats, and cost-optimal node sizing.
纯 Python 3.12 标准库 1D/2D CPU 与内存装箱调度器，支持 FFD/BFD/WFD 启发式算法、碎片率统计及机型选型推荐。

- Homepage: <https://superai.fan/plugins/binpack-load-plan>
- License: MIT

## Features / 核心功能

- **1D & 2D Vector Packing**: Packs scalar jobs or `(cpu, ram_gb)` workloads using First-Fit, Best-Fit, or Worst-Fit Decreasing.
  **1D/2D 向量装箱**：支持标量与 CPU/内存双维度任务的 FFD、BFD、WFD 启发式排布。
- **Utilization & Fragmentation Metrics**: Reports per-node slack, average/min utilization, fragmentation score, and theoretical lower bound.
  **利用率与碎片分析**：输出单节点余量、平均/最小利用率、碎片率与理论最少节点数。
- **Heuristic Comparator**: Runs `ffd`, `bfd`, and `wfd` side by side to select the tightest layout.
  **算法横向对比**：同步运行三种启发式算法并推荐最优方案。
- **Instance-Shape Optimizer**: Ranks candidate VM/node shapes by total hourly cost for the packed cluster.
  **机型成本优选**：比较候选节点规格并给出最低小时成本选型。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `pack_1d_bins` | Pack 1D sized items into fixed-capacity bins using FFD/BFD/WFD. |
| `pack_2d_nodes` | Pack CPU/RAM jobs into homogeneous worker nodes using FFD/BFD/WFD. |
| `compare_heuristics` | Compare FFD, BFD, and WFD on a 2D workload and select the winner. |
| `compute_lower_bound` | Compute theoretical minimum nodes required for CPU/RAM demands. |
| `recommend_node_size` | Rank candidate node shapes by total hourly cluster cost. |

## CLI Usage / 命令行用法

```bash
python -m src.binpack_load_plan --list-tools
python -m src.binpack_load_plan --tool pack_2d_nodes --args '{"jobs": [{"id": "a", "cpu": 2, "ram_gb": 4}, {"id": "b", "cpu": 3, "ram_gb": 8}], "node_cpu": 4, "node_ram_gb": 16}'
```

## Python API Example / Python 调用示例

```python
from src.binpack_load_plan import handle_tool

jobs = [{"id": "j1", "cpu": 2, "ram_gb": 4}, {"id": "j2", "cpu": 2, "ram_gb": 6}]
out = handle_tool("pack_2d_nodes", {"jobs": jobs, "node_cpu": 4, "node_ram_gb": 16, "heuristic": "bfd"})
print(out["ok"], out["result"]["node_count"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
