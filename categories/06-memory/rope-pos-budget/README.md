# RoPE Position Budget Planner / 位置衰减与重排规划器

Pure-Python (stdlib only, zero network) distance-aware context-position and chunk-reordering planner that models RoPE and U-shaped attention curves, anchors high-salience passages at head/tail slots, optimizes token budgets, and audits lost-in-the-middle risk.

纯 Python（仅标准库、零网络）长上下文位置预算与分块重排规划工具，用于模拟 RoPE 与 U 型注意力衰减曲线、将高显著度记忆锚定到首尾槽位、优化 Token 预算并检测中间遗失风险。

## Features / 核心特性

- **Attention-Decay Curve Modeling**: Computes slot weights for `u_shaped`, `recency_bias`, `primacy_bias`, and `rope_decay` curves.
- **Head/Tail Anchor Reordering**: Reorders passages to place the most salient chunks at peak head and tail attention anchors while respecting pinned slots.
- **Budget-Aware Selection**: Selects and orders passages within a hard `max_tokens` ceiling to maximize expected salience recall.
- **Strategy Comparison**: Compares `original`, `salience_desc`, `recency_asc`, and `u_anchor_optimal` layouts side by side.
- **Lost-in-the-Middle Audit**: Flags high-salience passages trapped in low-attention middle slots and suggests concrete swap moves.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
|------|------------------|-----------|
| `model_attention_curve` | Generate attention weights across context slots | 生成上下文槽位注意力权重曲线 |
| `reorder_for_recall` | Reorder passages to head/tail anchors for recall | 重排片段至首尾锚点最大化召回 |
| `allocate_token_budget` | Select and position passages under a token cap | 在 Token 上限内筛选并重排片段 |
| `compare_orderings` | Benchmark four ordering strategies side by side | 对比四种上下文排序策略得分 |
| `audit_lost_in_middle` | Flag buried high-salience chunks and swap fixes | 检测中间遗失片段并给出交换建议 |

## CLI Usage / 命令行用法

```bash
python -m src.rope_pos_budget --list-tools
python -m src.rope_pos_budget --tool model_attention_curve --args '{"num_slots":8,"profile":"u_shaped"}'
```

## Python API / Python 调用示例

```python
from src import handle_tool

passages = [
    {"id": "p1", "salience": 0.2, "tokens": 120},
    {"id": "p2", "salience": 0.95, "tokens": 150},
    {"id": "p3", "salience": 0.85, "tokens": 100},
    {"id": "p4", "salience": 0.1, "tokens": 90},
]
res = handle_tool("reorder_for_recall", {"passages": passages, "profile": "u_shaped"})
print(res["result"]["lift_pct"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
