# LLM VRAM & Quantization Estimator / 模型量化与显存估算器

Pure-Python 3.12 stdlib analytical calculator for LLM weight memory, GQA KV-cache sizing, GPU fit planning, and memory-bandwidth decode throughput ceilings.
纯 Python 3.12 标准库解析式大模型显存与吞吐计算器，估算量化权重体积、GQA KV-Cache 占用、GPU 适配方案与解码带宽上限。

- Homepage: <https://superai.fan/plugins/model-quant-est>
- License: MIT

## Features / 核心功能

- **Quantization Weight Footprint**: Computes VRAM for `FP32`, `FP16`, `BF16`, `FP8`, `INT8`, `Q8_0`, `Q6_K`, `Q5_K_M`, `Q4_K_M`, `INT4`, and `Q3_K_M` formats including metadata overhead.
  **量化权重估算**：覆盖多种主流浮点与整数量化精度及额外元数据开销。
- **GQA KV-Cache Sizing**: Models Grouped-Query Attention (`num_kv_heads < num_heads`), context length, batch size, and optional FP8 KV quantization.
  **GQA KV-Cache 估算**：精确按注意力头数、上下文长度、并发批大小及 KV 精度计算显存。
- **GPU Fit Matrix**: Evaluates single-GPU and multi-GPU tensor-parallel fit across common accelerator VRAM tiers (`16GB`/`24GB`/`48GB`/`80GB`/`141GB`).
  **GPU 适配矩阵**：自动推荐单卡或多卡张量并行部署方案与可用余量。
- **Bandwidth Throughput Ceiling**: Estimates theoretical decode tokens/sec from GPU memory bandwidth, active weights, and efficiency factor.
  **带宽吞吐上限**：依据显存带宽与活跃权重体积估算单流解码 tokens/s 上限。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `estimate_vram` | Calculate weight, KV-cache, activation/overhead, and total VRAM in GiB. |
| `gpu_fit_matrix` | Recommend single- and multi-GPU configurations fitting the estimated VRAM. |
| `estimate_throughput` | Compute memory-bandwidth-bound decode tokens/sec ceiling for a model & GPU tier. |
| `compare_quant_formats` | Compare VRAM, fit count, and bandwidth speed across multiple quantization formats. |

## CLI Usage / 命令行用法

```bash
python -m src.model_quant_est --list-tools
python -m src.model_quant_est --tool estimate_vram --args '{"params_b": 8, "quant": "Q4_K_M", "context_len": 8192, "batch_size": 4}'
```

## Python API Example / Python 调用示例

```python
from src.model_quant_est import handle_tool

out = handle_tool("estimate_vram", {"params_b": 70, "quant": "INT4", "context_len": 8192, "batch_size": 1, "num_layers": 80, "num_kv_heads": 8, "head_dim": 128})
print(out["ok"], out["result"]["total_vram_gib"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
