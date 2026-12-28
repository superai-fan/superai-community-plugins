# LLM GPU VRAM & Quantization Estimator / 大模型显存与量化成本估算器

`superai-gpu-vram-estimator` is a pure Python stdlib MCP plugin for estimating LLM inference/training VRAM budgets across quantization formats, sizing tensor-parallel GPU clusters, and generating hourly/monthly cloud GPU cost comparisons.

`superai-gpu-vram-estimator` 是一个纯 Python 标准库实现的 MCP 插件，用于估算大模型在不同量化精度下的权重、KV Cache 与激活显存，规划张量并行 GPU 拓扑并输出云端算力成本对比表。

## Tools / 工具列表

1. **`estimate_vram_footprint`** — Calculate weight, KV-cache (with GQA/MQA support), activation, runtime overhead, and optional training optimizer VRAM across `fp32`, `fp16`, `bf16`, `fp8`, `int8`, `int4`, or `q4_k_m`.
   - 计算权重、KV 缓存（支持 GQA/MQA）、激活值、运行时开销以及可选训练优化器显存占用。
2. **`recommend_gpu_topology`** — Rank valid tensor-parallel GPU counts (`1, 2, 4, 8, 16`) across a cloud GPU catalog with memory headroom, NVLink preference, and hourly/monthly cost estimates.
   - 结合显存余量与张量并行度，输出可选 GPU 型号、卡数及小时/月成本排名。
3. **`compare_quantization_matrix`** — Generate a side-by-side matrix comparing VRAM, cheapest fitting GPU setup, and monthly savings across multiple quantization levels.
   - 生成多量化精度横向对比矩阵，展示显存占用、最低成本 GPU 方案与月度节省幅度。
4. **`estimate_max_context_length`** — Solve the maximum context length that fits inside a target GPU memory budget for a given model, batch size, and quantization format.
   - 在指定 GPU 显存预算、并发批大小与量化格式下，反推可支持的最大上下文长度。

## CLI Usage / 命令行用法

```bash
python -m src.gpu_vram_estimator --list-tools

python -m src.gpu_vram_estimator --tool estimate_vram_footprint --args '{"params_billion":8,"quantization":"int4","num_layers":32,"hidden_size":4096,"num_kv_heads":8,"num_attention_heads":32,"context_length":8192,"batch_size":4}'
```

## Testing / 测试

```bash
python -m pytest -q
```

## Security & Privacy / 安全与隐私

- 100% Python 3.12 stdlib, zero external dependencies, zero network access.
- All estimates run locally from architectural parameters and caller-provided pricing catalogs.
