# Stiff ODE Solver / 刚性常微分方程隐式求解器

Pure-Python implicit integrator for stiff linear ODE systems `y' = J y + b`, featuring Backward Euler, Trapezoidal (Crank-Nicolson), stability-limit comparison against Forward Euler, and Jacobian eigenvalue stability diagnostics. Also includes a Newton-Raphson implicit step for the classic nonlinear Robertson/Van-der-Pol presets.

纯 Python 刚性常微分方程隐式积分工具，支持线性系统 `y' = J y + b` 的后向欧拉与梯形法（Crank-Nicolson）求解、与显式前向欧拉的稳定性对比、雅可比特征值及刚性比评估，以及非线性预设系统的牛顿隐式迭代求解。

## Features / 核心功能

- **Solve Stiff Linear (`solve_stiff_linear`)**: Solve `y' = J y + b` via `backward_euler`, `trapezoidal`, or `forward_euler` with exact Gaussian elimination and optional step downsampling.
- **Solve Nonlinear Preset (`solve_nonlinear_stiff`)**: Backward-Euler with Newton-Raphson Jacobian iteration for built-in stiff presets (`logistic_stiff`, `vanderpol`, `decay_coupled`).
- **Jacobian Stability (`analyze_stability`)**: Estimate stiffness ratio, trace/determinant (exact eigenvalues for 2x2 and symmetric systems), stability verdict, and Forward-Euler critical step size `dt_max`.
- **Compare Methods (`compare_methods`)**: Run Forward Euler, Backward Euler, and Trapezoidal on the same stiff linear problem and compare boundedness/blow-up and final states.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `solve_stiff_linear` | Implicit Backward-Euler / Trapezoidal linear ODE solver | 后向欧拉/梯形法求解刚性线性 ODE |
| `solve_nonlinear_stiff` | Backward-Euler + Newton preset stiff nonlinear solver | 牛顿隐式迭代求解非线性刚性预设系统 |
| `analyze_stability` | Compute stiffness ratio, eigenvalues, stability limit | 分析雅可比特征值、刚性比与步长稳定性 |
| `compare_methods` | Compare explicit vs implicit solvers on stiff systems | 对比显式与隐式积分器的稳定性与结果 |

## CLI Usage / 命令行用法

```bash
python -m src.ode_stiff_solver --list-tools
python -m src.ode_stiff_solver --tool analyze_stability --args '{"jacobian":[[-1000,0],[0,-1]]}'
```

## Python API Example / Python 调用示例

```python
from src.ode_stiff_solver import handle_tool

res = handle_tool("solve_stiff_linear", {"matrix": [[-1000, 0], [0, -1]], "y0": [1, 1], "dt": 0.1, "steps": 10, "method": "backward_euler"})
print(res["result"]["final_y"])
```

## License / 许可证

MIT License. Copyright (c) 2026 SuperAI Open-Source Community.
