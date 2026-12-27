# DPO Loss & Margin Calculator / DPO 偏好损失与边界计算器

Offline analytical DPO, IPO, and SimPO-lite preference-optimization calculator built with pure Python 3.12 stdlib and zero network calls.

基于纯 Python 3.12 标准库的离线 DPO/IPO/SimPO-lite 偏好优化解析计算插件，零网络依赖。

## Features / 核心功能

- Compute DPO loss (with optional label smoothing `cDPO`), implicit reward margins, win probability, and gradient magnitude `sigma(-beta * delta)`.
- Sweep KL-regularization `beta` values to analyze margin sharpness and gradient saturation sensitivity.
- Compare DPO, IPO (squared margin), and SimPO-lite (length-normalized reference-free margin) on identical log-prob pairs.
- Evaluate batches of chosen/rejected preference pairs to report mean loss, reward accuracy, margin quantiles, and noisy-label candidates.

- 计算 DPO 损失（含可选标签平滑 `cDPO`）、隐式奖励边界、胜率与梯度权重。
- 扫描 KL 约束系数 `beta`，分析奖励边界锐度与梯度饱和敏感性。
- 在同一组对数概率样本上横向对比 DPO、IPO 与 SimPO-lite（长度归一化无参考模型）目标函数。
- 批量评估偏好对数据集，输出平均损失、奖励准确率、边界分位与疑似噪声样本。

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `calc_dpo_loss` | Compute DPO/cDPO loss, implicit rewards, margin, and gradient weight for one pair. | 计算单组偏好对的 DPO/cDPO 损失、隐式奖励、边界与梯度权重。 |
| `sweep_beta` | Sweep KL-beta across a grid and report margin/gradient sensitivity. | 扫描 KL-beta 参数网格并分析损失与梯度变化。 |
| `compare_objectives` | Compare DPO, IPO, and SimPO-lite objectives on a chosen/rejected pair. | 对比 DPO、IPO 与 SimPO-lite 三种偏好优化损失。 |
| `batch_eval_pairs` | Evaluate a batch of preference pairs for loss, accuracy, and hard/noisy pairs. | 批量评估偏好对损失、准确率及疑似翻转噪声样本。 |

## CLI Usage / 命令行用法

```bash
python -m src.dpo_loss_calc --list-tools
python -m src.dpo_loss_calc --tool calc_dpo_loss --args '{"pi_chosen": -12.0, "pi_rejected": -15.0, "ref_chosen": -13.0, "ref_rejected": -14.0, "beta": 0.1}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

res = handle_tool(
    "compare_objectives",
    {
        "pi_chosen": -10.5, "pi_rejected": -14.2,
        "ref_chosen": -11.0, "ref_rejected": -13.0,
        "chosen_len": 20, "rejected_len": 35,
    },
)
assert res["ok"] is True
print(res["result"]["objectives"])
```

## License / 许可证

MIT License. Copyright (c) 2026 SuperAI Open-Source Community.
