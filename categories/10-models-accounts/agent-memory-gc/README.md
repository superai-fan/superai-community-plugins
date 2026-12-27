# Agent Memory GC Planner / 智能体记忆垃圾回收器

Offline agent memory garbage-collection and compaction planner built with pure Python 3.12 stdlib and zero network calls.

基于纯 Python 3.12 标准库的离线智能体记忆垃圾回收与压缩规划插件，零网络依赖。

## Features / 核心功能

- Score memory entries by recency decay, citation frequency, active-goal linkage, pin flags, and token-efficiency density.
- Plan strict token-budget compaction actions (`keep`, `summarize`, or `evict`) with guaranteed pin protection.
- Simulate multi-turn GC cycles to track live memory size, reclaimable tokens, and retention health over time.
- Audit pinned-memory bloat so locked entries do not starve the working context budget.

- 综合时效衰减、引用频次、目标关联、置顶标记与 Token 价值密度对记忆条目打分。
- 在严格 Token 预算下规划 `keep`（保留）、`summarize`（摘要）与 `evict`（淘汰）动作。
- 仿真多轮 GC 回收周期，跟踪工作集占用、回收总量与保留率趋势。
- 审计置顶条目占比，防止过度锁定导致可用预算枯竭。

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `score_memory_items` | Rank memory items using recency, citations, goal links, and value per token. | 基于时效、引用、目标关联与 Token 密度对记忆评分排序。 |
| `plan_gc_compaction` | Assign `keep`, `summarize`, or `evict` actions to satisfy a token budget. | 在目标 Token 预算下生成保留/摘要/淘汰回收计划。 |
| `simulate_gc_rounds` | Replay multi-round memory growth and periodic GC compaction sweeps. | 仿真多轮记忆增长与周期性回收效果曲线。 |
| `audit_memory_pins` | Flag over-pinned memory pools and stale pinned entries consuming budget. | 审计置顶条目占比过高或长期未引用的风险。 |

## CLI Usage / 命令行用法

```bash
python -m src.agent_memory_gc --list-tools
python -m src.agent_memory_gc --tool plan_gc_compaction --args '{"token_budget": 1000, "items": [{"id": "m1", "tokens": 400, "age_turns": 1, "citations": 3, "pinned": true}]}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

res = handle_tool(
    "plan_gc_compaction",
    {
        "token_budget": 600,
        "items": [
            {"id": "goal", "tokens": 200, "age_turns": 0, "citations": 4, "goal_linked": True},
            {"id": "old_log", "tokens": 500, "age_turns": 25, "citations": 0},
        ],
    },
)
assert res["ok"] is True
print(res["result"]["actions"])
```

## License / 许可证

MIT License. Copyright (c) 2026 SuperAI Open-Source Community.
