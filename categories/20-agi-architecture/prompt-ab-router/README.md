# Deterministic Traffic Split & Bandit Router / 提示词确定性分流与多臂老虎机路由器

`superai-prompt-ab-router` is a pure-stdlib MCP plugin for deterministic consistent-hash prompt A/B bucketing, UCB1/Thompson bandit allocation, and sample-ratio mismatch (SRM) auditing.

本插件为纯 Python 3.12 标准库实现的提示词分流与多臂老虎机路由器，支持一致性哈希粘性分桶、UCB1 与 Thompson Sampling 离线仿真以及样本比例失衡（SRM）检测。

## Tools / 工具清单

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `assign_variant` | Assigns a deterministic sticky variant using SHA-256 salted bucketing across weighted variants. | 基于 SHA-256 加盐哈希分桶为实体分配确定性粘性提示词变体。 |
| `audit_bucket_split` | Buckets a batch of entity IDs and checks observed vs expected weights for Sample Ratio Mismatch (chi-square). | 批量分桶实体 ID 并通过卡方统计量检测样本比例失衡（SRM）。 |
| `ucb1_select` | Computes UCB1 confidence bounds from arm pull/reward stats and picks the next prompt variant to serve. | 基于各变体调用与奖励统计计算 UCB1 上置信界并推荐下一选择。 |
| `simulate_bandit` | Runs a seeded offline multi-armed bandit simulation (`ucb1` or `thompson`) reporting reward and cumulative regret. | 运行可复现的离线多臂老虎机仿真（`ucb1` 或 `thompson`）并输出总奖励与累计遗憾。 |

## CLI Usage / 命令行用法

```bash
python -m src.prompt_ab_router --list-tools
python -m src.prompt_ab_router --tool assign_variant --args '{"entity_id":"user-42","variants":[{"id":"control","weight":50},{"id":"v2","weight":50}]}'
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
