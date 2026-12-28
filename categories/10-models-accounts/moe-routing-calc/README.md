# MoE Routing Calculator / MoE 专家路由计算器

Offline analytical Mixture-of-Experts (MoE) sizing and routing-balance calculator built with pure Python 3.12 stdlib and zero network calls.

基于纯 Python 3.12 标准库的离线混合专家（MoE）参数、路由均衡与显存带宽解析计算插件，零网络依赖。

## Features / 核心功能

- Compute total vs active parameters per token, sparsity ratio, and shared/routed FFN footprint.
- Evaluate Switch-Transformer auxiliary load-balancing loss, entropy, and Gini imbalance from routing distributions.
- Simulate expert capacity-factor overflow, token-drop rates, and padded buffer overhead.
- Estimate per-token weight-memory bandwidth and arithmetic intensity across batch sizes and dtypes.

- 计算 MoE 模型的总参数量、单 Token 激活参数量、稀疏度与共享/路由专家占比。
- 计算 Switch-Transformer 辅助负载均衡损失、路由熵值与基尼不均衡系数。
- 仿真不同专家容量因子下的溢出丢弃率与填充缓冲区开销。
- 估算不同批大小与精度下的单步权重显存带宽需求与瓶颈类型。

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `calc_active_params` | Calculate total, active, and non-embedding parameters plus sparsity ratio. | 计算总参数、激活参数、共享专家与稀疏率。 |
| `calc_load_balance` | Compute Switch aux loss, CV, Gini imbalance, and normalized entropy. | 计算辅助负载均衡损失、变异系数、基尼指数与熵。 |
| `simulate_capacity_factor` | Measure token overflow drops and wasted padding across capacity factors. | 仿真给定容量因子下的 Token 丢弃率与填充开销。 |
| `estimate_moe_bandwidth` | Estimate weight footprint, bytes read per step, and roof-line balance. | 估算权重显存占用、单步读取字节数与带宽耗时。 |

## CLI Usage / 命令行用法

```bash
python -m src.moe_routing_calc --list-tools
python -m src.moe_routing_calc --tool calc_active_params --args '{"num_layers": 32, "hidden_dim": 4096, "ffn_dim": 14336, "num_experts": 8, "top_k": 2}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

res = handle_tool(
    "calc_load_balance",
    {"token_fractions": [0.25, 0.25, 0.25, 0.25], "prob_means": [0.25, 0.25, 0.25, 0.25]},
)
assert res["ok"] is True
print(res["result"]["aux_loss"], res["result"]["balanced"])
```

## License / 许可证

MIT License. Copyright (c) 2026 SuperAI Open-Source Community.
