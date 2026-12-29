# Sparse Matrix Kit / 稀疏矩阵计算工具

Pure-Python CSR/COO sparse matrix toolkit offering format conversion, sparse matrix-vector multiply, transpose, sparse matrix-matrix multiply, Conjugate Gradient (CG) solver for SPD systems, and dense-vs-sparse memory comparison.

纯 Python CSR/COO 稀疏矩阵工具箱，支持格式转换、稀疏矩阵向量乘、转置、稀疏矩阵乘法、对称正定线性方程组共轭梯度求解与内存占用对比。

## Features / 核心功能

- **Convert & Stats (`convert_sparse`)**: Convert between dense, COO, and CSR representations, computing nnz, sparsity ratio, and estimated byte savings vs float64 dense storage.
- **Matrix-Vector Multiply (`sparse_matvec`)**: Compute `y = A * x` directly in CSR format plus output norm stats.
- **Transpose (`sparse_transpose`)**: Efficient O(nnz + cols) CSR transpose returning both CSR and COO views.
- **Matrix Multiply (`sparse_matmul`)**: Sparse-sparse product `C = A * B` pruning near-zero cancellations.
- **Conjugate Gradient Solver (`solve_cg`)**: Solve symmetric positive-definite `A x = b` via CG with residual norm tracking and convergence report.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `convert_sparse` | Convert dense/COO/CSR and compare memory footprint | 转换稠密/COO/CSR 并对比内存节省 |
| `sparse_matvec` | Compute sparse matrix-vector product y = A x | 计算稀疏矩阵向量乘积 y = A x |
| `sparse_transpose` | Transpose sparse matrix in CSR/COO format | 计算稀疏矩阵转置 |
| `sparse_matmul` | Multiply two sparse matrices A * B | 计算两个稀疏矩阵的乘积 A * B |
| `solve_cg` | Solve SPD system A x = b via Conjugate Gradient | 用共轭梯度法求解对称正定方程组 |

## CLI Usage / 命令行用法

```bash
python -m src.sparse_matrix_kit --list-tools
python -m src.sparse_matrix_kit --tool solve_cg --args '{"matrix":{"shape":[2,2],"coo":[[0,0,4],[0,1,1],[1,0,1],[1,1,3]]},"b":[1,2]}'
```

## Python API Example / Python 调用示例

```python
from src.sparse_matrix_kit import handle_tool

res = handle_tool(
    "solve_cg",
    {"matrix": {"shape": [2, 2], "coo": [[0, 0, 4], [0, 1, 1], [1, 0, 1], [1, 1, 3]]}, "b": [1, 2]},
)
print(res["result"]["x"])  # [0.090909091, 0.636363636]
```

## License / 许可证

MIT License. Copyright (c) 2026 SuperAI Open-Source Community.
