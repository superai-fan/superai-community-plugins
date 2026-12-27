# Tiered Working/Short/Long Memory Planner (`superai-agent-memory-ttl`)

**English** | Pure Python 3.12 stdlib MCP plugin that manages promotion, demotion, TTL expiration, and token-budget eviction across working, episodic, and semantic memory tiers using recency, access-frequency, and salience scoring.

**中文** | 纯 Python 3.12 标准库 MCP 插件，基于新近度、访问频率与显著性评分，在工作记忆（working）、情景记忆（episodic）与语义记忆（semantic）三层之间规划晋升、降级、TTL 过期与 Token 预算淘汰。

## Tools / 工具列表

| Tool | Description (EN / ZH) |
| --- | --- |
| `score_memory_entries` | Score entries by recency, salience, and access frequency / 按新近度、显著性与访问频次为记忆条目打分 |
| `plan_tier_transitions` | Recommend promote, demote, keep, or evict actions across tiers / 生成分层晋升、降级、保留或淘汰建议 |
| `enforce_tier_budgets` | Fit each memory tier inside token caps with overflow spill/eviction / 按各层 Token 上限执行溢出下放或淘汰 |
| `simulate_ttl_horizon` | Project surviving entries and token footprint over future hours / 模拟未来时间窗口内的记忆留存与 Token 占用 |

## CLI Usage / 命令行用法

```bash
python -m src.agent_memory_ttl --list-tools
python -m src.agent_memory_ttl --tool score_memory_entries --args '{"entries":[{"id":"m1","tier":"working","tokens":120,"age_hours":2,"salience":0.8,"access_count":4}]}'
```
