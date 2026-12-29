# Quantization Error Simulator / 权重量化误差仿真器

Offline analytical weight and KV quantization error simulator built with pure Python 3.12 stdlib and zero network calls.

基于纯 Python 3.12 标准库的离线权重与 KV 量化误差解析仿真插件，零网络依赖。

## Features / 核心功能

- Simulate symmetric/asymmetric Round-to-Nearest (RTN) quantization across configurable bit widths.
- Simulate group-wise INT4 quantization (with optional AWQ-style salient-channel scaling) and exact effective bits/weight including scale overhead.
- Simulate 4-bit NormalFloat (`nf4_lite`) quantile codebook quantization and FP8 E4M3-lite mantissa rounding.
- Compare MSE, RMSE, max absolute error, SQNR (dB), and cosine similarity across all methods on Gaussian, Laplace, or outlier-heavy synthetic tensors.

- 支持任意位宽的对称/非对称最近舍入（RTN）量化仿真。
- 支持分组 INT4 量化（含 AWQ 风格显著通道缩放）并核算包含缩放因子开销的有效位宽。
- 支持 4 位正态浮点码本（`nf4_lite`）与 FP8 E4M3-lite 尾数舍入量化仿真。
- 在高斯、拉普拉斯与含离群值分布上横向对比各方法的 MSE、SQNR（dB）、最大误差与余弦相似度。

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `quantize_rtn` | Measure RTN quantization error for a vector at a chosen bit width. | 评估指定位宽下 RTN 量化的误差指标。 |
| `quantize_group_int4` | Evaluate group-wise INT4 quantization with scale overhead and optional salient scaling. | 评估分组 INT4 量化（含缩放开销与显著通道保护）的误差。 |
| `quantize_nf4_lite` | Evaluate 4-bit NormalFloat codebook quantization over normalized weights. | 评估 4 位 NormalFloat 码本量化在归一化权重上的误差。 |
| `compare_quant_methods` | Compare RTN, group INT4, NF4-lite, and FP8-lite on provided or synthetic tensors. | 横向对比 RTN、分组 INT4、NF4-lite 与 FP8-lite 的量化质量。 |

## CLI Usage / 命令行用法

```bash
python -m src.quant_awq_calc --list-tools
python -m src.quant_awq_calc --tool compare_quant_methods --args '{"distribution": "outlier", "length": 256, "seed": 42}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

res = handle_tool("compare_quant_methods", {"distribution": "gaussian", "length": 256, "group_size": 64})
assert res["ok"] is True
print(res["result"]["best_quality_method"], res["result"]["best_sqnr_db"])
```

## License / 许可证

MIT License. Copyright (c) 2026 SuperAI Open-Source Community.
