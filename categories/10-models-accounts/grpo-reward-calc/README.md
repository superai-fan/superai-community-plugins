# GRPO Reward Calculator / GRPO 组相对奖励计算器

Offline analytical RLVR/GRPO advantage, loss, and reward-hygiene calculator built with pure Python 3.12 stdlib and zero network calls.

基于纯 Python 3.12 标准库的离线 RLVR/GRPO 组相对优势、损失与奖励异常检测插件，零网络依赖。

## Features / 核心功能

- Compute group-relative normalized advantages `(r - mean) / (std + eps)` and optionally Dr.GRPO unscaled centering.
- Compute clipped PPO/GRPO surrogate objective plus non-negative Schulman `k3` KL-divergence penalty.
- Detect reward-hacking anomalies including length-reward correlation, degenerate zero-variance groups, and z-score outliers.
- Sweep KL coefficient `beta` across candidate values to balance policy drift against reward gain.

- 计算组相对归一化优势 `(r - mean) / (std + eps)`，并支持 Dr.GRPO 无方差缩放中心化模式。
- 计算裁剪代理目标损失与非负 Schulman `k3` KL 散度惩罚项。
- 识别奖励作弊信号：长度-奖励异常相关、全组零方差退化与高分异常离群点。
- 扫描 KL 惩罚系数 `beta`，权衡策略偏移与奖励提升。

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `calc_group_advantages` | Normalize rollout rewards within a prompt group and detect zero-variance collapse. | 在单个提示分组内计算归一化优势并检测零方差退化。 |
| `calc_grpo_loss` | Compute clipped surrogate loss, ratio clip rate, and Schulman `k3` KL penalty. | 计算裁剪代理损失、比率裁剪率与 `k3` KL 惩罚项。 |
| `detect_reward_hacking` | Flag length-reward inflation, degenerate groups, and outlier spikes across rollouts. | 在采样批次中检测长度膨胀、零方差与高分异常作弊信号。 |
| `sweep_kl_coeff` | Sweep KL coefficient `beta` values and compare total objective and KL share. | 扫描 KL 系数 `beta` 网格并对比 KL 惩罚占比。 |

## CLI Usage / 命令行用法

```bash
python -m src.grpo_reward_calc --list-tools
python -m src.grpo_reward_calc --tool calc_group_advantages --args '{"rewards": [0.0, 1.0, 1.0, 0.2]}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

res = handle_tool("calc_group_advantages", {"rewards": [0.0, 0.5, 1.0, 1.0]})
assert res["ok"] is True
print(res["result"]["advantages"], res["result"]["degenerate"])
```

## License / 许可证

MIT License. Copyright (c) 2026 SuperAI Open-Source Community.
