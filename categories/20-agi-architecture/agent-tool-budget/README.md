# Per-Tool Call Quota & Cost Ceiling Guard (`superai-agent-tool-budget`)

**English** | Pure Python 3.12 stdlib MCP plugin that audits agent tool-call traces against per-tool call quotas, spend ceilings, and recursion-depth caps, flagging runaway patterns and projecting remaining step budgets.

**中文** | 纯 Python 3.12 标准库 MCP 插件，用于对照单工具调用配额、费用上限与嵌套深度阈值审计智能体执行轨迹，检测失控重试并预测剩余步骤预算。

## Tools / 工具列表

| Tool | Description (EN / ZH) |
| --- | --- |
| `audit_tool_quotas` | Check call counts, spend, and depth against per-tool budgets / 审计各工具调用次数、花费与深度配额 |
| `detect_runaway_calls` | Detect burst retries, identical-arg repeats, and spend spikes / 检测突发重试、同参重复与费用尖峰 |
| `project_remaining_budget` | Project remaining affordable calls per tool and burn rate / 预测各工具剩余可调用次数与消耗速率 |
| `recommend_quota_caps` | Suggest safe p95-buffered quotas from historical traces / 基于历史轨迹推荐带 p95 缓冲的安全配额 |

## CLI Usage / 命令行用法

```bash
python -m src.agent_tool_budget --list-tools
python -m src.agent_tool_budget --tool audit_tool_quotas --args '{"trace":[{"tool":"search","cost_usd":0.02,"depth":1}],"quotas":{"search":{"max_calls":5,"max_cost_usd":0.1}}}'
```
