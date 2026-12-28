# Eval Sample-Size & Statistical Power Lab (`superai-prompt-ab-power`)

**English** | Pure Python 3.12 stdlib MCP plugin for planning and checking LLM A/B prompt experiments: required sample sizes, minimum detectable effect (MDE), statistical power, and paired McNemar / two-proportion confidence bands.

**中文** | 纯 Python 3.12 标准库 MCP 插件，用于大模型提示词 A/B 评测实验设计：计算所需样本量、最小可检测效应（MDE）、实际统计功效、两比例差异置信区间以及配对 McNemar 检验。

## Tools / 工具列表

| Tool | Description (EN / ZH) |
| --- | --- |
| `calc_sample_size` | Required per-variant sample size for two-proportion A/B test / 计算双比例 A/B 检验每组所需样本量 |
| `calc_mde` | Minimum detectable effect given budget `n` per variant / 给定每组样本量计算最小可检测提升幅度 |
| `calc_power` | Achieved statistical power for an observed effect and sample size / 计算给定效应量与样本量下的统计功效 |
| `compare_paired_results` | Paired McNemar chi-square, p-value, and difference CI / 执行配对 McNemar 检验与差异置信区间计算 |

## CLI Usage / 命令行用法

```bash
python -m src.prompt_ab_power --list-tools
python -m src.prompt_ab_power --tool calc_sample_size --args '{"baseline_rate":0.7,"target_rate":0.78,"alpha":0.05,"power":0.8}'
```
