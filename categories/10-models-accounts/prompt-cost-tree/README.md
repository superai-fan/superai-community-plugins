# Prompt Cost Attribution Tree / 提示词成本归因树

Offline hierarchical prompt and agent cost-attribution engine built with pure Python 3.12 stdlib and zero network calls.

基于纯 Python 3.12 标准库的离线层级化提示词与智能体成本归因插件，零网络依赖。

## Features / 核心功能

- Roll up nested prompt/agent trees (system instructions, tool schemas, RAG chunks, subagents, retries) into exact token and USD shares.
- Support cache-hit token discounts and separate input/output pricing per node.
- Identify top-cost pruning levers with estimated savings under configurable reduction rates.
- Diff baseline vs candidate cost trees and check category share caps against budget allocations.

- 将嵌套的提示词/智能体节点（系统指令、工具定义、RAG 片段、子智能体、重试）递归汇总为精确的 Token 与美元占比。
- 支持节点级缓存命中折扣及输入/输出独立单价。
- 按类别输出高成本剪枝杠杆与预估可节省金额。
- 对比基线与候选成本树，校验各类别成本占比是否超出预算配额上限。

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `rollup_cost_tree` | Recursively aggregate tokens, USD cost, and share percentages across a cost tree. | 递归汇总成本树的 Token、美元成本与占比明细。 |
| `find_pruning_levers` | Rank the highest-impact nodes and categories for token/cost reduction. | 按收益排序最值得裁剪优化的节点与类别杠杆。 |
| `compare_cost_trees` | Diff baseline vs candidate cost trees by total USD, tokens, and category deltas. | 对比基线与候选成本树的总额、Token 与分类差值。 |
| `check_budget_allocation` | Validate category cost shares and total USD against declared budget caps. | 校验各类别占比与总成本是否符合预算上限。 |

## CLI Usage / 命令行用法

```bash
python -m src.prompt_cost_tree --list-tools
python -m src.prompt_cost_tree --tool rollup_cost_tree --args '{"tree": {"name": "root", "children": [{"name": "sys", "category": "system", "input_tokens": 1200}]}}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

tree = {
    "name": "agent_turn",
    "children": [
        {"name": "system_prompt", "category": "system", "input_tokens": 1000},
        {"name": "rag_context", "category": "rag", "input_tokens": 3500},
    ],
}
res = handle_tool("rollup_cost_tree", {"tree": tree})
assert res["ok"] is True
print(res["result"]["total_cost_usd"], res["result"]["by_category"])
```

## License / 许可证

MIT License. Copyright (c) 2026 SuperAI Open-Source Community.
