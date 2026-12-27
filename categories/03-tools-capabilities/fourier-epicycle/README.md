# Fourier Epicycle Lab / 二维轮廓傅里叶描述子工具

Pure-Python 2D closed-contour Fourier descriptor and epicycle analysis toolkit for shape compression, invariant feature extraction (translation, scale, rotation), low-harmonic reconstruction, and contour similarity matching.

纯 Python 二维闭合轮廓傅里叶描述子与本轮分析工具箱，提供平移/缩放/旋转不变特征提取、低阶谐波轮廓重构、重建误差评估与形状相似度比较。

## Features / 核心功能

- **Extract Descriptors (`extract_descriptors`)**: Resample a closed 2D polygon uniformly and compute its complex DFT Fourier descriptors ordered by harmonic magnitude (epicycles).
- **Normalize Invariants (`normalize_descriptors`)**: Strip DC component (translation invariance), scale by fundamental `|Z_1|` (scale invariance), and take magnitudes (rotation & start-point invariance).
- **Reconstruct Shape (`reconstruct_contour`)**: Rebuild 2D contour coordinates from the top `k` harmonics and compute RMSE reconstruction error vs original contour.
- **Compare Shapes (`compare_shapes`)**: Compute Euclidean distance and cosine similarity between normalized invariant descriptor vectors of two shapes.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `extract_descriptors` | Compute complex DFT epicycles of a closed 2D contour | 计算闭合轮廓的复数 DFT 本轮谐波系数 |
| `normalize_descriptors` | Extract translation/scale/rotation invariant descriptor | 提取平移/缩放/旋转不变的傅里叶特征 |
| `reconstruct_contour` | Reconstruct contour from top-K harmonics + RMSE | 用前 K 阶谐波重构轮廓并评估误差 |
| `compare_shapes` | Compare similarity of two 2D closed contours | 计算两个二维闭合轮廓的形状相似度 |

## CLI Usage / 命令行用法

```bash
python -m src.fourier_epicycle --list-tools
python -m src.fourier_epicycle --tool extract_descriptors --args '{"points":[[0,0],[2,0],[2,2],[0,2]],"samples":16}'
```

## Python API Example / Python 调用示例

```python
from src.fourier_epicycle import handle_tool

sq1 = [[0, 0], [1, 0], [1, 1], [0, 1]]
sq2 = [[10, -5], [10, 5], [20, 5], [20, -5]]
res = handle_tool("compare_shapes", {"shape_a": sq1, "shape_b": sq2})
print(res["result"]["distance"])  # ~0.0
```

## License / 许可证

MIT License. Copyright (c) 2026 SuperAI Open-Source Community.
