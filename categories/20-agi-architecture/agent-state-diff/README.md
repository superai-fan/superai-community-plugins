# Agent Checkpoint State Diff & Time-Travel Lab / 智能体检查点状态差异与回溯器

`superai-agent-state-diff` is a pure-stdlib MCP plugin for deep-diffing agent state snapshots, validating invariants across checkpoints, and pinpointing divergence steps between runs.

本插件为纯 Python 3.12 标准库实现的智能体检查点状态差异与时间旅行回溯工具，支持嵌套状态对比、不变量校验、分叉点定位与补丁重放。

## Tools / 工具清单

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `diff_states` | Computes recursive deep diff (`added`, `removed`, `changed`, `type_changed`) between two agent state dicts with SHA-256 hashes. | 计算两个智能体状态快照的递归深度差异（新增、删除、变更、类型变化）与 SHA-256 指纹。 |
| `find_divergence` | Compares two sequences of checkpoint snapshots to pinpoint the first step where state trajectories diverge. | 对比两条检查点序列，精确定位状态首次发生分叉的步骤与差异路径。 |
| `check_invariants` | Checks declarative state invariants (`exists`, `eq`, `ne`, `max_len`, `min_val`, `max_val`, `monotonic_non_decreasing`) across checkpoints. | 在检查点序列上校验声明式状态不变量（存在、相等、长度/值域上限与单调不减）。 |
| `rewind_and_patch` | Rewinds to a target checkpoint index and applies a deterministic patch object to create a branched snapshot. | 回溯到指定检查点并应用确定性补丁生成新的分支快照与哈希。 |

## CLI Usage / 命令行用法

```bash
python -m src.agent_state_diff --list-tools
python -m src.agent_state_diff --tool diff_states --args '{"before":{"step":1,"mem":["a"]},"after":{"step":2,"mem":["a","b"]}}'
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
