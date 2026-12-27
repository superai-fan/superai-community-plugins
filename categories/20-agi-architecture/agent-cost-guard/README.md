# Per-Session Token & Dollar Budget Ledger (`superai-agent-cost-guard`)

**English** | Pure Python 3.12 stdlib MCP plugin that accounts cumulative per-session input, output, and cached tokens against model pricing tables, issuing warning thresholds, hard stop gates, and runway projections.

**中文** | 纯 Python 3.12 标准库 MCP 插件，按模型定价表实时核算单会话输入、输出与缓存 Token 消耗，提供预警阈值、硬熔断判定、缓存节省统计与剩余轮次预测。

## Tools / 工具列表

| Tool | Description (EN / ZH) |
| --- | --- |
| `record_session_ledger` | Compute cumulative spend, cached savings, and gate status / 核算会话累计花费、缓存省费与门控状态 |
| `check_step_gate` | Pre-flight check whether a proposed step fits the budget / 在执行前判定下一步是否超出预算上限 |
| `summarize_model_breakdown` | Break down tokens and cost across models and step roles / 按模型与步骤角色汇总 Token 和费用占比 |
| `forecast_session_runway` | Forecast remaining affordable turns from recent burn rate / 基于近期消耗速率预测剩余可运行轮次 |

## CLI Usage / 命令行用法

```bash
python -m src.agent_cost_guard --list-tools
python -m src.agent_cost_guard --tool record_session_ledger --args '{"events":[{"model":"standard","input_tokens":1200,"output_tokens":300,"cached_tokens":400}],"budget_usd":0.5}'
```
