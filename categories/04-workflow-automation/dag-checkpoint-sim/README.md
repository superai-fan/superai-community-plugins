# DAG Checkpoint Optimizer (`superai-dag-checkpoint-sim`)

Pure-stdlib crash-recovery checkpoint placement optimizer based on the Young and Daly optimal checkpointing formulas.

纯标准库崩溃恢复检查点布局优化器，基于 Young 与 Daly 最优检查点间隔公式构建。

## Features / 功能特性

- **Young & Daly Formula / 最优间隔公式**: Computes first-order Young interval, higher-order Daly interval, expected overhead ratio, and efficiency for a given checkpoint cost and MTBF.
- **Recovery Cost Simulation / 恢复成本仿真**: Models expected wasted recompute, checkpoint write overhead, recovery restart cost, and deterministic fault-injection replays.
- **Interval Cost Sweep / 成本曲线扫描**: Evaluates a range of candidate intervals to locate the minimum total wall-clock time sweet spot.
- **DAG Boundary Placement / DAG 边界检查点**: Places checkpoints at topological task/stage boundaries respecting compute cost, state size, and checkpoint budget limits.
- **Policy Audit / 策略审计**: Flags missing checkpoints, excessive overhead, oversized restart exposure, and misconfigured MTBF assumptions.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `compute_young_daly` | Compute Young and Daly optimal checkpoint intervals | 计算 Young 与 Daly 最优检查点间隔 |
| `simulate_recovery_cost` | Estimate or replay recovery cost over job duration | 估算或回放作业周期内的恢复成本 |
| `sweep_checkpoint_intervals` | Generate interval-vs-wall-clock recovery cost curves | 扫描检查点间隔与总耗时的成本曲线 |
| `place_dag_checkpoints` | Place checkpoints at DAG task boundaries under budget | 在预算约束下规划 DAG 边界检查点 |
| `audit_checkpoint_policy` | Score checkpointing policy safety and efficiency | 审计检查点策略的安全性与效率 |

## CLI Usage / 命令行用法

```text
python -m src.dag_checkpoint_sim --list-tools
python -m src.dag_checkpoint_sim --tool compute_young_daly --args '{"checkpoint_cost_sec":120,"mtbf_sec":14400}'
```

## Python API Example / Python 调用示例

```python
from dag_checkpoint_sim import handle_tool

res = handle_tool(
    "compute_young_daly",
    {"checkpoint_cost_sec": 120, "mtbf_sec": 14400, "recovery_cost_sec": 60},
)
print(res["result"]["daly_interval_sec"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
