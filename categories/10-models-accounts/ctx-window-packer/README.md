# Context Window Packer / 上下文窗口装填器

Pure-Python 3.12 stdlib greedy and 0/1 knapsack context-window packer for assembling multi-section LLM prompts under strict token budgets.
纯 Python 3.12 标准库贪心与 0/1 背包上下文窗口装填器，用于在严格 Token 预算与输出预留约束下编排多分区提示词。

- Homepage: <https://superai.fan/plugins/ctx-window-packer>
- License: MIT

## Features / 核心功能

- **Budget & Output Reserve Enforcement**: Tracks total context window, output reserve, framing overhead, and per-section token caps.
  **预算与预留控制**：严格区分总上下文上限、输出预留、消息封装开销与各分区上限。
- **Greedy & Knapsack Strategies**: Supports priority/density greedy selection (`greedy`), exact scaled 0/1 knapsack optimization (`knapsack`), and `pinned`-first packing.
  **贪心与背包策略**：支持按优先级密度贪心装填、按比例缩放的 0/1 背包优化以及必选（pinned）项优先装填。
- **Dependency Resolution & Telemetry**: Respects `depends_on` relationships, prevents orphan dependent items, and emits dropped-item reasons with utilization ratios.
  **依赖约束与丢弃统计**：自动验证 `depends_on` 前置项，记录每个被丢弃片段的具体原因及各分区 Token 占比。
- **Budget Simulation**: Sweeps multiple window budgets to compare included items, dropped count, and retained priority value.
  **多预算扫描模拟**：对比不同上下文预算下的装填率、丢弃数量与保留总权重。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `pack_context` | Pack candidate items under a strict token budget using `greedy` or `knapsack` strategy. |
| `estimate_items` | Compute token estimates and section totals for a list of candidate items. |
| `validate_dependencies` | Detect missing dependencies and dependency cycles among candidate items. |
| `simulate_budgets` | Sweep multiple context budgets and compare utilization and retained value. |
| `format_packed_prompt` | Render packed items in canonical section order as text or message list. |

## CLI Usage / 命令行用法

```bash
python -m src.ctx_window_packer --list-tools
python -m src.ctx_window_packer --tool pack_context --args '{"budget": 100, "reserve_output": 20, "items": [{"id": "sys", "section": "system", "content": "Be concise.", "priority": 10, "pinned": true}]}'
```

## Python API Example / Python 调用示例

```python
from src.ctx_window_packer import handle_tool

out = handle_tool(
    "pack_context",
    {
        "budget": 120,
        "reserve_output": 20,
        "strategy": "knapsack",
        "items": [
            {"id": "sys", "section": "system", "tokens": 20, "priority": 100, "pinned": True},
            {"id": "doc1", "section": "retrieved", "tokens": 50, "priority": 60},
            {"id": "doc2", "section": "retrieved", "tokens": 45, "priority": 55},
        ],
    },
)
print(out["ok"], out["result"]["packed_ids"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
