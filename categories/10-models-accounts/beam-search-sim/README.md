# Beam Search & Sampling Simulator / 束搜索与采样解码仿真器

Offline pure-Python token-decoding simulator built with pure Python 3.12 stdlib and zero network calls.

基于纯 Python 3.12 标准库的离线 Token 解码策略仿真插件，零网络依赖。

## Features / 核心功能

- Apply temperature scaling, repetition penalty, `top_k`, nucleus `top_p`, and `min_p` filtering over raw logits.
- Run deterministic greedy decoding and beam search with length penalty and EOS handling.
- Measure entropy, perplexity, candidate pruning ratio, and probability mass retained per step.
- Compare greedy, beam search, and seeded sampling strategies side by side on the same logit matrix.

- 支持温度缩放、重复惩罚、`top_k`、核采样 `top_p` 与 `min_p` 截断过滤。
- 支持确定性贪心解码与带长度惩罚及 EOS 终止的束搜索解码。
- 计算每步熵值、困惑度、候选剪枝率与保留概率质量。
- 在同一 Logit 矩阵上横向对比贪心、束搜索与随机采样解码结果。

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `apply_sampling_filters` | Transform a single logit vector with temperature, repetition penalty, top-k, top-p, and min-p. | 对单步 Logit 向量执行温度、重复惩罚与采样过滤，返回概率分布。 |
| `decode_greedy` | Decode a step-by-step logit matrix using greedy argmax with optional repetition penalty. | 使用贪心解码处理逐步 Logit 矩阵（支持重复惩罚）。 |
| `decode_beam_search` | Run beam search with configurable beam width, length penalty, and EOS token. | 运行支持束宽、长度惩罚与 EOS 的束搜索解码。 |
| `compare_decoders` | Compare greedy, beam search, and seeded nucleus sampling on a logit matrix. | 对比贪心、束搜索与核采样在同一矩阵上的输出与置信度。 |

## CLI Usage / 命令行用法

```bash
python -m src.beam_search_sim --list-tools
python -m src.beam_search_sim --tool apply_sampling_filters --args '{"logits": [3.0, 2.0, 1.0, 0.1], "top_k": 2, "temperature": 0.8}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

res = handle_tool(
    "decode_beam_search",
    {
        "vocab": ["a", "b", "c"],
        "logit_steps": [[2.0, 1.8, 0.2], [0.1, 2.5, 0.5]],
        "beam_width": 2,
    },
)
assert res["ok"] is True
print(res["result"]["best"]["tokens"])
```

## License / 许可证

MIT License. Copyright (c) 2026 SuperAI Open-Source Community.
