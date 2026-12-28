# Memory Decay Prune / 记忆衰减修剪规划器

Pure-Python 3.12 stdlib memory lifecycle and forgetting-curve pruning planner.
纯 Python 3.12 标准库离线记忆生命周期与遗忘曲线修剪规划插件。

- Homepage: <https://superai.fan/plugins/memory-decay-prune>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Forgetting-Curve Scoring**: Combines exponential Ebbinghaus decay or power-law decay with access frequency boost (`log1p`), importance weight, and pin overrides.
  **遗忘曲线评分**：融合指数/幂律衰减、访问频次增益、重要性权重与置顶保护规则。
- **Budget-Aware Pruning Plans**: Respects `max_items` and `max_tokens` budgets while classifying memories into `keep`, `merge_candidate`, `archive`, and `prune` with clear rationales.
  **预算约束修剪规划**：在条数与 token 上限内自动划分保留、待合并、归档与修剪清单并附带原因说明。
- **Retention Simulation**: Projects active memory count, token usage, average retention, and prune checkpoints across N days.
  **保留演化模拟**：确定性模拟未来 N 天记忆池规模、token 占用与平均留存变化。
- **Merge Candidate Discovery**: Finds overlapping stale memories via EN+CJK token Jaccard similarity to consolidate before pruning.
  **合并候选发现**：基于中英文词元 Jaccard 相似度识别可汇总压缩的冗余记忆。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `score_memories` | Score every memory record using decay curve, frequency, importance, and pin status. |
| `plan_prune` | Build a storage-budget pruning plan (`keep`, `merge_candidates`, `archive`, `prune`). |
| `simulate_retention` | Simulate retention and budget pruning checkpoints over N days. |
| `find_merge_candidates` | Detect redundant or stale memory pairs with high token overlap. |
| `explain_score` | Explain every score component and threshold gap for one memory ID. |

## CLI Usage / 命令行用法

```bash
python -m src.memory_decay_prune --list-tools
python -m src.memory_decay_prune --tool score_memories --args '{"memories": [{"id": "m1", "text": "Release checklist", "age_days": 5, "access_count": 4, "importance": 0.8}]}'
```

## Python API Example / Python 调用示例

```python
from src.memory_decay_prune import handle_tool

memories = [
    {"id": "m1", "text": "Core architecture principle", "importance": 0.9, "access_count": 8, "pinned": True, "age_days": 20},
    {"id": "m2", "text": "Temporary scratch note", "importance": 0.2, "access_count": 0, "age_days": 180},
]
out = handle_tool("plan_prune", {"memories": memories, "max_items": 1})
print(out["ok"], out["result"]["summary"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
