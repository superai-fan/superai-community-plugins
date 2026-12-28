# LoRA / Full Fine-Tune vs Prompting TCO (`gpu-finetune-cost`)

Bilingual FinOps TCO lab comparing prompt-engineered API spend against LoRA and full fine-tuning (training GPU hours, data curation, retrain cadence, and inference hosting) to compute exact break-even monthly token volume.

微调训练与提示工程总拥有成本测算器：综合数据准备、GPU 训练时长、重训频率与推理托管成本，横向对比提示工程 API、LoRA 微调与全参微调的月度 TCO 与盈亏平衡调用量。

## Tools / 工具列表

1. **`compare_finetune_tco`** (`横向对比提示工程与微调 TCO`): Evaluates `prompt_api`, `lora_finetune`, and `full_finetune` total cost of ownership over a multi-month horizon, returning the lowest-TCO strategy and savings.
2. **`estimate_training_run_cost`** (`估算单次微调训练 GPU 耗时与费用`): Calculates GPU count, estimated training hours, compute dollars, and storage overhead from parameter count (billions), dataset tokens, epochs, and LoRA vs full method.
3. **`find_breakeven_volume`** (`求解微调相对 API 的盈亏平衡调用量`): Solves the exact monthly request volume at which LoRA or full fine-tuning breaks even with prompt-engineered flagship API calls.
4. **`retrain_cadence_matrix`** (`评估不同重训周期下的 TCO 敏感性`): Sweeps retrain intervals (weekly, biweekly, monthly, quarterly) showing how model drift erodes or preserves fine-tuning savings.

## CLI Usage / 命令行用法

```bash
python -m src.gpu_finetune_cost --list-tools
python -m src.gpu_finetune_cost --tool compare_finetune_tco --args '{"monthly_requests":2000000,"prompt_input_tokens":1500,"finetune_input_tokens":300,"avg_output_tokens":200}'
```

## Testing / 测试

```bash
python -m pytest -q
```
