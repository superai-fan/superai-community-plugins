# Polynomial Algebra & Roots Solver / 多项式代数与求根拟合器

Pure-Python 3.12 stdlib polynomial algebra, Horner evaluation, Durand-Kerner complex root finder, Lagrange interpolation, and least-squares curve fitting toolkit.
纯 Python 3.12 标准库多项式代数、求值、复数求根、拉格朗日插值与最小二乘拟合工具包，系数按降幂 `[a_n, ..., a_1, a_0]` 约定，零外部依赖、零联网调用。

- Homepage: <https://superai.fan>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Algebra & Calculus**: Adds, subtracts, multiplies, divides (quotient + remainder), differentiates, and integrates polynomials with human-readable formatting.
  **代数与微积分**：支持加减乘除、求导、不定积分与格式化表达式输出。
- **Horner Evaluation**: Evaluates `P(x)` and `P'(x)` accurately across single or batched points in `O(n)` operations.
  **Horner 高效求值**：同步输出函数值与一阶导数值。
- **Complex & Real Root Finding**: Solves linear/quadratic equations analytically and higher-degree polynomials via Durand-Kerner simultaneous iteration with residual verification.
  **全复数域求根**：同时返回实根、复根与代入残差 `|P(r)|`。
- **Interpolation & Least-Squares Fit**: Computes exact Lagrange interpolating polynomials and degree-`d` least-squares regressions with `R²` and `RMSE`.
  **插值与拟合**：支持拉格朗日插值与最小二乘多项式回归。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `poly_arithmetic` | Run `add`, `subtract`, `multiply`, `divide`, `differentiate`, or `integrate` on polynomials. |
| `poly_compute` | Compute `P(x)` and `P'(x)` at one or more x values using Horner's scheme. |
| `find_roots` | Find all real and complex roots of a polynomial with residual norms. |
| `lagrange_interpolate` | Build the exact Lagrange interpolating polynomial through `(x, y)` points. |
| `poly_least_squares_fit` | Fit a degree-`d` polynomial via least-squares returning coeffs, R², and RMSE. |

## CLI Usage / 命令行用法

```bash
python -m src.poly_roots_solver --list-tools
python -m src.poly_roots_solver --tool find_roots --args '{"coeffs": [1, -6, 11, -6]}'
```

## Python API Example / Python 调用示例

```python
from src.poly_roots_solver import handle_tool

out = handle_tool("find_roots", {"coeffs": [1, 0, -4]})
print(out["ok"], out["result"]["real_roots"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
