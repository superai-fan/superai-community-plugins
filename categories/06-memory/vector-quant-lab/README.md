# Vector Quant Lab / 向量相似度与量化基准器

Pure-Python 3.12 stdlib float vector similarity search and quantization benchmark (int8 & 1-bit binary).
纯 Python 3.12 标准库离线向量相似度检索与 int8 / 1-bit 量化压缩基准工具。

- Homepage: <https://superai.fan/plugins/vector-quant-lab>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Multi-Metric Top-K Search**: Exact brute-force top-K retrieval using `cosine`, `dot`, or `l2` distance.
  **多度量精确检索**：支持余弦相似度、点积与欧氏距离 L2 Top-K 检索。
- **Int8 Scalar Quantization**: Symmetric per-vector or global int8 quantization with dequantized MSE, MAE, and cosine fidelity checks.
  **int8 标量量化**：支持按向量对称量化与反量化，输出 MSE、MAE 与余弦保真度。
- **1-Bit Binary Sign Hashing**: Compresses float vectors into packed binary bits and compares Hamming similarity rankings.
  **1-bit 符号二值量化**：将浮点向量压缩为位串并通过汉明距离排序。
- **Recall@K Benchmark**: Measures Recall@K drop, rank correlation, and memory compression ratio vs float32 baseline.
  **Recall@K 基准评估**：对比量化前后 Recall@K 损失与字节压缩比。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `search_vectors` | Run exact top-K vector search using `cosine`, `dot`, or `l2`. |
| `quantize_int8` | Quantize float vectors to int8 and report compression ratio and reconstruction MSE/MAE. |
| `quantize_binary` | Encode float vectors as 1-bit binary sign hashes and search by Hamming similarity. |
| `benchmark_quantization` | Benchmark int8 and binary quantization recall@K drop and compression vs float32. |
| `vector_stats` | Compute dimension, norm distribution, sparsity ratio, and float32 memory footprint. |

## CLI Usage / 命令行用法

```bash
python -m src.vector_quant_lab --list-tools
python -m src.vector_quant_lab --tool vector_stats --args '{"vectors": [{"id": "v1", "values": [0.1, 0.2, 0.3]}]}'
```

## Python API Example / Python 调用示例

```python
from src.vector_quant_lab import handle_tool

vecs = [{"id": "a", "values": [1.0, 0.2, -0.5]}, {"id": "b", "values": [-0.9, 0.1, 0.7]}]
out = handle_tool("search_vectors", {"vectors": vecs, "query": [0.9, 0.2, -0.4], "metric": "cosine", "top_k": 1})
print(out["ok"], out["result"]["results"][0]["id"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
