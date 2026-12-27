# Theta Sketch Cardinality Engine / Theta草图基数估计器

Pure-Python (stdlib only, zero network) Theta Sketch cardinality engine supporting exact-to-sampling mode transitions, sketch-level `union`/`intersection`/`a_not_b` set algebra, Jaccard similarity estimation, and error-bound analysis.

纯 Python（仅标准库、零网络）Theta Sketch 基数估计引擎，支持精确模式到采样模式自动切换、草图级并集/交集/差集代数运算、Jaccard 估算与置信区间分析。

## Features / 核心特性

- **Exact-to-Sampling KMV Sketch**: Uses 64-bit SHA-256 normalized hashes (`[0, 1)`) keeping `theta = 1.0` until exceeding `k` entries, then smoothly shrinking `theta`.
- **Sketch-Level Set Algebra**: Executes `union`, `intersection`, and `a_not_b` using `theta = min(theta_i)` without re-reading raw items.
- **Confidence Bounds**: Computes standard error and 95% confidence intervals alongside exact ground truth for validation.
- **Jaccard Estimation**: Estimates `|A ∩ B| / |A ∪ B|` directly from Theta Sketches.
- **RSE & Memory Sweeps**: Demonstrates `1 / sqrt(k)` relative-standard-error scaling and memory savings vs raw sets.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
|------|------------------|-----------|
| `build_sketch` | Build a Theta Sketch and inspect mode, `theta`, and CI | 构建 Theta 草图并输出模式与置信区间 |
| `set_operation` | Run `union`, `intersection`, or `a_not_b` on sketches | 执行草图级并集、交集与差集估算 |
| `estimate_jaccard` | Estimate Jaccard similarity purely from sketches | 基于草图估算两集合 Jaccard 相似度 |
| `error_curve` | Sweep `k` to plot theoretical & empirical RSE | 扫描名义容量 `k` 评估误差衰减 |
| `compare_vs_exact` | Benchmark sketch memory & error vs exact set | 对比草图与精确集合的内存与误差 |

## CLI Usage / 命令行用法

```bash
python -m src.hll_theta_sketch --list-tools
python -m src.hll_theta_sketch --tool set_operation --args '{"items_left":["a","b","c"],"items_right":["b","c","d"],"op":"intersection","k":64}'
```

## Python API / Python 调用示例

```python
from src import handle_tool

left = [f"u_{i}" for i in range(500)]
right = [f"u_{i}" for i in range(250, 750)]
res = handle_tool("estimate_jaccard", {"items_left": left, "items_right": right, "k": 128})
print(res["result"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
