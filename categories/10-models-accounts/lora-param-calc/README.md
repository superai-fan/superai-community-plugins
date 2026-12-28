# LoRA & QLoRA Parameter Calculator / LoRA/QLoRA 参数显存计算器

Offline LoRA, QLoRA, and DoRA fine-tuning resource planner built with pure Python 3.12 stdlib and zero network calls.

基于纯 Python 3.12 标准库的离线 LoRA/QLoRA/DoRA 微调参数与显存规划插件，零网络依赖。

## Features / 核心功能

- Compute exact trainable adapter parameter counts and percentages for LoRA, QLoRA, and DoRA across attention/FFN target modules.
- Estimate total training VRAM broken down into base weights, adapters, gradients, optimizer states (AdamW FP32 / 8-bit / SGD), and activations.
- Model activation checkpointing savings and total training FLOPs / throughput estimates for a given GPU budget.
- Compare full fine-tuning, LoRA, QLoRA, and DoRA side by side and recommend rank configurations that fit target VRAM.

- 精确计算 LoRA、QLoRA 与 DoRA 在指定注意力/FFN 目标模块上的可训练参数量与占比。
- 按基座权重、适配器、梯度、优化器状态（AdamW/8-bit/SGD）与激活值拆分估算训练总显存。
- 量化激活重计算显存节省及给定步数/数据集规模下的训练 FLOPs。
- 横向对比全量微调、LoRA、QLoRA 与 DoRA，并按显存预算推荐合适秩（rank）。

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `calc_lora_params` | Calculate trainable adapter parameter counts and adapter storage size. | 计算适配器可训练参数量、占比与磁盘体积。 |
| `estimate_training_vram` | Estimate VRAM breakdown and training FLOPs for a fine-tuning configuration. | 估算微调显存明细、是否溢出与训练 FLOPs。 |
| `compare_finetune_modes` | Compare full, LoRA, QLoRA, and DoRA memory and compute requirements. | 对比全量、LoRA、QLoRA 与 DoRA 的显存与算力需求。 |
| `recommend_rank_config` | Recommend highest feasible LoRA rank and checkpointing setting for a GPU cap. | 在给定 GPU 显存上限下推荐可行秩配置与优化器。 |

## CLI Usage / 命令行用法

```bash
python -m src.lora_param_calc --list-tools
python -m src.lora_param_calc --tool estimate_training_vram --args '{"mode": "qlora", "base_params_b": 7, "num_layers": 32, "hidden_dim": 4096, "ffn_dim": 11008, "rank": 16, "gpu_vram_gb": 24}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

res = handle_tool(
    "compare_finetune_modes",
    {"base_params_b": 7, "num_layers": 32, "hidden_dim": 4096, "ffn_dim": 11008, "rank": 16, "gpu_vram_gb": 24},
)
assert res["ok"] is True
print(res["result"]["fitting_modes"])
```

## License / 许可证

MIT License. Copyright (c) 2026 SuperAI Open-Source Community.
