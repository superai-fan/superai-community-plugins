# Matrix SVD & PCA / 矩阵特征分解与 PCA 工具

Pure-Python PCA, covariance analysis, symmetric Jacobi eigendecomposition, and thin SVD toolkit with zero external dependencies.

纯 Python 实现的 PCA 主成分分析、协方差矩阵计算、对称 Jacobi 特征值分解及薄奇异值分解工具箱，零第三方依赖。

## Features / 核心功能

- **Symmetric Eigen (`jacobi_eigen`)**: Exact cyclic/max-pivot Jacobi diagonalization for symmetric matrices, returning sorted eigenvalues, orthonormal eigenvectors, and max off-diagonal residual.
- **PCA Fit & Project (`fit_pca`)**: Center or z-score standardize sample matrices, extract principal components, explained variance ratios, cumulative scree table, scores, and reconstruction MSE.
- **Thin SVD (`compute_svd`)**: Compute `U`, singular values `S`, and `V^T` via eigendecomposition of `A^T A`, returning rank, condition number, and Frobenius reconstruction error.
- **Covariance / Correlation (`covariance_matrix`)**: Sample/population covariance and Pearson correlation matrices with feature summary statistics.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `jacobi_eigen` | Symmetric matrix eigendecomposition via Jacobi rotations | 对称矩阵 Jacobi 特征值分解 |
| `fit_pca` | Run PCA returning loadings, variance ratios, and projection | 执行 PCA 返回载荷、方差解释率与投影 |
| `compute_svd` | Thin SVD decomposition returning U, S, V^T and error | 薄奇异值分解并校验重构误差 |
| `covariance_matrix` | Sample/population covariance or correlation matrix | 计算样本/总体协方差或相关系数矩阵 |

## CLI Usage / 命令行用法

```bash
python -m src.matrix_svd_pca --list-tools
python -m src.matrix_svd_pca --tool jacobi_eigen --args '{"matrix": [[4,1],[1,3]]}'
```

## Python API Example / Python 调用示例

```python
from src.matrix_svd_pca import handle_tool

res = handle_tool("fit_pca", {"data": [[1, 2], [2, 4], [3, 6], [4, 8]], "n_components": 1})
print(res["result"]["explained_variance_ratio"])  # [1.0]
```

## License / 许可证

MIT License. Copyright (c) 2026 SuperAI Open-Source Community.
