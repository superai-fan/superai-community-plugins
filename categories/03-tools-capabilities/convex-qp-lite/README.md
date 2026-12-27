# Convex QP & Lasso Lite / 凸二次规划与正则优化器

Pure-Python convex quadratic programming (QP) toolkit implementing projected gradient descent (box and probability-simplex constraints), Frank-Wolfe conditional gradient optimization, Ridge (L2) and Lasso (L1 coordinate descent) regression, and KKT optimality residual diagnostics.

纯 Python 凸二次规划（QP）优化工具箱，实现盒约束与单纯形投影梯度下降、Frank-Wolfe 条件梯度法、Ridge/Lasso 正则化回归以及 KKT 最优性残差诊断。

## Features / 核心功能

- **Projected Gradient QP (`solve_qp_pgd`)**: Minimize `0.5 x^T Q x + c^T x` over box `[lower, upper]` or probability simplex `{x >= 0, sum(x) = 1}`, returning KKT optimality residual and convergence stats.
- **Frank-Wolfe QP (`solve_qp_frank_wolfe`)**: Projection-free conditional gradient solver over the probability simplex reporting duality gap at termination.
- **Ridge / Lasso Regression (`solve_ridge_lasso`)**: Closed-form Ridge (`L2`) and soft-threshold coordinate descent Lasso (`L1`), reporting weights, MSE, R^2, and sparsity count.
- **Check KKT (`check_kkt`)**: Evaluate gradient, feasibility violation, and box-constrained KKT projected-gradient residual for any candidate vector `x`.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `solve_qp_pgd` | Projected gradient QP on box or simplex constraints | 盒约束/单纯形投影梯度二次规划求解 |
| `solve_qp_frank_wolfe` | Frank-Wolfe QP over probability simplex + gap | 单纯形 Frank-Wolfe 求解与对偶间隙 |
| `solve_ridge_lasso` | Ridge (L2) or Lasso (L1) regression solver | Ridge/Lasso 正则回归求解与稀疏统计 |
| `check_kkt` | Compute box-constrained KKT optimality residual | 计算候选解的 KKT 最优性残差 |

## CLI Usage / 命令行用法

```bash
python -m src.convex_qp_lite --list-tools
python -m src.convex_qp_lite --tool solve_qp_pgd --args '{"Q":[[2,0],[0,2]],"c":[-2,-4],"constraint":"box","lower":[0,0],"upper":[5,5]}'
```

## Python API Example / Python 调用示例

```python
from src.convex_qp_lite import handle_tool

res = handle_tool("solve_qp_pgd", {"Q": [[2, 0], [0, 2]], "c": [-2, -4], "constraint": "box", "lower": [0, 0], "upper": [5, 5]})
print(res["result"]["x"])  # [1.0, 2.0]
```

## License / 许可证

MIT License. Copyright (c) 2026 SuperAI Open-Source Community.
