# Matrix Linear Algebra Kit / 矩阵线性代数计算工具包

Pure-Python 3.12 stdlib dense matrix linear algebra toolkit with zero external numerical libraries and zero network calls.
纯 Python 3.12 标准库稠密矩阵线性代数工具包，零第三方科学计算依赖、零联网调用。

- Homepage: <https://superai.fan>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Matrix Operations & Norms**: Supports addition, subtraction, multiplication, scalar scaling, transpose, trace, and Frobenius / L1 / L-inf norms.
  **基础运算与范数**：支持加减乘、数乘、转置、迹以及多种矩阵范数。
- **Partial-Pivoting LU Solver**: Computes determinant, solves linear systems `Ax = b`, calculates `A⁻¹`, estimates condition number, and flags singular or ill-conditioned matrices.
  **列主元 LU 分解**：支持行列式、方程组求解、矩阵求逆与病态条件数检测。
- **Modified Gram-Schmidt QR**: Factorizes `A = Q · R` with orthogonality and reconstruction residual verification.
  **QR 分解**：输出正交矩阵 Q、上三角矩阵 R 及重构误差指标。
- **Power-Iteration Eigen & Cosine Similarity**: Estimates dominant eigenvalue/eigenvector with residual checks and computes dot products, Euclidean/Manhattan distances, and pairwise cosine similarity matrices.
  **幂迭代特征值与余弦相似度**：估算主特征对并支持批量向量相似度矩阵。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `matrix_basic_op` | Perform add, subtract, multiply, transpose, trace, scale, or norms on matrices. |
| `lu_solve_and_inv` | Compute determinant, solve Ax = b, invert A, and estimate condition number via LU. |
| `qr_decompose` | Run modified Gram-Schmidt QR decomposition returning Q, R, and residual norms. |
| `power_eigen` | Estimate dominant eigenvalue and eigenvector using power iteration. |
| `vector_similarity` | Compute cosine similarity, dot product, and L1/L2 distances between vectors. |

## CLI Usage / 命令行用法

```bash
python -m src.matrix_linalg_kit --list-tools
python -m src.matrix_linalg_kit --tool lu_solve_and_inv --args '{"a": [[2, 1], [1, 3]], "b": [5, 10]}'
```

## Python API Example / Python 调用示例

```python
from src.matrix_linalg_kit import handle_tool

out = handle_tool("vector_similarity", {"u": [1, 0, 1], "v": [1, 1, 0]})
print(out["ok"], out["result"]["cosine_similarity"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
