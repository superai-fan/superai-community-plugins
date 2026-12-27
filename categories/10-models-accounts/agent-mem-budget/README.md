# Agent Memory Budget Allocator / 智能体记忆分区预算器

Pure-Python 3.12 stdlib context-partition budget allocator for multi-turn agents: coordinates `system`, `tools`, `rag`, `scratchpad`, `history`, and `output_reserve` budgets with dynamic spill/rebalance rules and utilization warnings.
纯 Python 3.12 标准库多轮智能体上下文分区预算分配器，协调系统指令、工具定义、RAG 检索、草稿区、对话历史与输出预留并支持动态重平衡与告警。

- Homepage: <https://superai.fan/plugins/agent-mem-budget>
- License: MIT

## Features / 核心功能

- **Six-Partition Allocation**: Computes target ceilings from default or custom partition shares while strictly locking `output_reserve` and protected minimum floors.
  **六分区预算分配**：支持自定义权重分配，严格锁定输出预留空间与各分区最小保底。
- **Dynamic Spill & Rebalance**: Transfers slack tokens from under-utilized partitions into overflowing partitions according to explicit priority order before trimming.
  **动态溢出借用**：按优先级将闲置分区配额借给溢出分区，最大化窗口利用率。
- **Multi-Turn Trajectory Simulation**: Simulates growth across turns to pinpoint exactly when history/scratchpad pressure triggers eviction or summarization.
  **多轮增长模拟**：模拟多轮对话中各分区膨胀，预测触发摘要或淘汰的轮次。
- **Utilization & Pressure Warnings**: Flags near-capacity partitions, oversized tool definitions, and compressed output margins.
  **利用率与压力告警**：标出接近上限的分区、过大的工具声明与紧张的输出空间。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `allocate_budget` | Compute target token ceilings for all agent context partitions. |
| `rebalance_usage` | Rebalance actual partition usage via donor-to-borrower slack transfers and report trims. |
| `simulate_turns` | Simulate partition growth across N turns and pinpoint compaction trigger turns. |
| `recommend_profile` | Suggest partition weights tuned for `chat`, `rag`, `coding`, or `research` agent modes. |

## CLI Usage / 命令行用法

```bash
python -m src.agent_mem_budget --list-tools
python -m src.agent_mem_budget --tool allocate_budget --args '{"window_tokens": 32000, "output_reserve": 4000}'
```

## Python API Example / Python 调用示例

```python
from src.agent_mem_budget import handle_tool

out = handle_tool(
    "rebalance_usage",
    {"window_tokens": 16000, "usage": {"system": 1200, "tools": 1500, "rag": 6500, "scratchpad": 1200, "history": 3500}},
)
print(out["ok"], out["result"]["status"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
