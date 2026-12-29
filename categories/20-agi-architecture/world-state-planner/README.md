# STRIPS / GOAP Goal-State Action Planner / 目标导向行动规划器 GOAP

`superai-world-state-planner` is a pure-stdlib MCP plugin implementing deterministic STRIPS/GOAP symbolic planning with A* and BFS search, replanning diffs, validation, and Mermaid rendering.

本插件为纯 Python 3.12 标准库实现的 STRIPS/GOAP 符号行动规划器，支持 A*/BFS 最优规划、状态重规划差异对比、动作序列校验及 Mermaid 执行轨迹渲染。

## Tools / 工具清单

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `plan_actions` | Searches for a minimum-cost action plan from initial world state to goal predicates using A* (unsatisfied-goal heuristic) or BFS. | 使用 A* 或 BFS 在给定初始状态、目标谓词与动作集上搜索最小代价行动序列。 |
| `replan_diff` | Computes a fresh plan from an updated runtime state and diffs it against the previous plan (retained, dropped, inserted steps, cost delta). | 从变化后的新状态重新规划并与旧计划对比，输出保留/移除/新增步骤与代价变化。 |
| `validate_plan` | Simulates an explicit action sequence step-by-step, checking precondition satisfaction, state transitions, and final goal achievement. | 逐步仿真指定动作序列，校验每步前置条件、增删效果状态转移及最终目标是否达成。 |
| `render_plan_mermaid` | Renders a computed plan trace as a Mermaid flowchart showing action nodes, costs, and state-transition deltas. | 将规划结果渲染为包含动作节点、代价与状态增量标签的 Mermaid 流程图。 |

## CLI Usage / 命令行用法

```bash
python -m src.world_state_planner --list-tools
python -m src.world_state_planner --tool plan_actions --args '{"initial_state":{"has_data":false},"goal":{"published":true},"actions":[{"name":"fetch","cost":1,"pre":{},"eff":{"has_data":true}},{"name":"publish","cost":2,"pre":{"has_data":true},"eff":{"published":true}}]}'
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
