# RK4 Numerical ODE Integrator / RK4 常微分方程数值积分器

Pure-Python 3.12 stdlib numerical ODE integrator implementing Euler, Midpoint, and 4th-order Runge-Kutta (`RK4`) solvers for coupled dynamical systems and linear matrix ODEs.
纯 Python 3.12 标准库常微分方程数值积分插件，内置 Euler、中点法与四阶龙格-库塔 (`RK4`) 算法，零外部依赖、零联网调用。

- Homepage: <https://superai.fan>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Classic Coupled Systems**: Includes `exponential`, `logistic`, `harmonic`, `damped_oscillator`, `lotka_volterra`, and `sir` epidemic models with built-in conservation invariant checks.
  **经典动力系统预设**：内置指数、逻辑斯蒂、谐振子、阻尼振子、捕食者-猎物及 SIR 传染病模型。
- **Arbitrary Linear Matrix ODEs**: Solves `dy/dt = A · y + b` for any coupled linear system safely without dynamic code execution.
  **任意线性耦合系统**：通过矩阵参数安全求解多维线性微分方程。
- **Method Comparison & Conservation Drift**: Benchmarks `euler`, `midpoint`, and `rk4` side-by-side measuring energy or population conservation drift.
  **积分器对比与守恒监测**：量化不同阶数方法的数值漂移差异。
- **Equilibrium & CSV/JSON Export**: Detects steady-state convergence, extrema, and oscillation peaks while emitting sampled trajectories in JSON or CSV.
  **平衡态检测与数据导出**：支持采样轨迹导出 CSV 与 JSON。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `integrate_system` | Integrate a preset ODE system with `euler`, `midpoint`, or `rk4`. |
| `integrate_linear_ode` | Integrate a coupled linear ODE system `dy/dt = A y + b`. |
| `compare_integrators` | Compare `euler`, `midpoint`, and `rk4` drift and final states on a system. |
| `detect_equilibrium` | Analyze a trajectory for steady-state convergence, extrema, and peaks. |
| `list_systems` | List all built-in ODE system presets, parameters, and invariants. |

## CLI Usage / 命令行用法

```bash
python -m src.ode_rk4_solver --list-tools
python -m src.ode_rk4_solver --tool integrate_system --args '{"system": "harmonic", "y0": [1.0, 0.0], "t_end": 6.28318, "dt": 0.05}'
```

## Python API Example / Python 调用示例

```python
from src.ode_rk4_solver import handle_tool

out = handle_tool("integrate_system", {"system": "sir", "y0": [990, 10, 0], "t_end": 40, "dt": 0.1})
print(out["ok"], out["result"]["conservation_drift"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
