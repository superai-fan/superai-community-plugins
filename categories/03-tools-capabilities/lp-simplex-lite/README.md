# Two-Phase Simplex LP Solver / 两阶段单纯形线性规划求解器

Pure-Python 3.12 stdlib two-phase Simplex linear-programming solver with Bland's anti-cycling rule, dual shadow prices, slack reporting, and feasibility checks.
纯 Python 3.12 标准库两阶段单纯形线性规划求解器，内置 Bland 防循环规则，支持影子价格、松弛量分析与可行性诊断，零外部依赖、零联网调用。

- Homepage: <https://superai.fan>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Two-Phase Simplex Solver**: Maximizes or minimizes linear objectives over non-negative variables with mixed `<=`, `>=`, and `=` constraints.
  **两阶段单纯形法**：支持混合不等式与等式约束，准确识别最优、不可行与无界状态。
- **Slack & Binding Analysis**: Reports exact slack/surplus values and flags binding constraints limiting the objective.
  **松弛量与紧约束识别**：精准定位限制目标值的瓶颈约束。
- **Shadow Prices (Dual Sensitivity)**: Extracts marginal objective change per unit increase in each constraint RHS.
  **影子价格分析**：量化各约束资源边际价值。
- **Feasibility & Allocation Presets**: Validates candidate points against constraints and solves resource-allocation / diet-style blending problems concisely.
  **可行性核验与资源分配**：一键校验候选解并支持简洁字典式建模。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `solve_lp` | Solve a linear program (max/min) under `<=`, `>=`, `=` constraints using two-phase Simplex. |
| `check_feasibility` | Check a candidate decision vector against all LP constraints and compute slack/objective. |
| `sensitivity_sweep` | Sweep one constraint RHS across delta values and compare optimal objective/binding shifts. |
| `solve_blend_problem` | Solve a named resource-allocation/blending LP returning optimal quantities and bottlenecks. |
| `verify_duality` | Verify primal-vs-dual objective consistency on a solved LP problem. |

## CLI Usage / 命令行用法

```bash
python -m src.lp_simplex_lite --list-tools
python -m src.lp_simplex_lite --tool solve_lp --args '{"sense": "max", "c": [3, 2], "constraints": [{"a": [2, 1], "op": "<=", "b": 10}, {"a": [1, 2], "op": "<=", "b": 8}]}'
```

## Python API Example / Python 调用示例

```python
from src.lp_simplex_lite import handle_tool

out = handle_tool("solve_lp", {"sense": "max", "c": [3, 5], "constraints": [{"a": [1, 0], "op": "<=", "b": 4}, {"a": [0, 2], "op": "<=", "b": 12}, {"a": [3, 2], "op": "<=", "b": 18}]})
print(out["ok"], out["result"]["status"], out["result"]["objective"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
