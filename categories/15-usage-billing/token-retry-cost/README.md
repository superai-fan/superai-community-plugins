# API Error-Retry Cost Amplification Model (`token-retry-cost`)

Bilingual FinOps tool quantifying how 429/5xx retries, billed timeout attempts, and multi-step agent self-correction loops amplify effective cost-per-completed-task, with circuit-breaker savings estimates.

接口重试放大效应与无效成本测算器：针对大模型 API 网关与智能体工作流，精确测算 429/5xx 重试、计费超时重发及多轮自纠错循环造成的成本放大倍数与熔断止损收益。

## Tools / 工具列表

1. **`model_retry_amplification`** (`测算重试放大倍数与无效支出`): Computes expected attempts per task, completion probability, billed-failure waste, amplification multiplier, and effective cost-per-completed-task given retry rate, `max_retries`, and billed-fraction assumptions.
2. **`simulate_agent_loop_cost`** (`测算多步智能体自纠错循环成本`): Models multi-step workflows with per-step failure/correction probability and context growth across loop iterations.
3. **`compare_retry_caps`** (`对比不同最大重试上限的成本与成功率`): Sweeps `max_retries` (0..5) to show the Pareto trade-off between task completion rate and wasted retry spend.
4. **`analyze_error_code_waste`** (`按错误码拆解日志无效重试账单`): Groups observed API error logs by status/category (`429`, `500`, `503`, `timeout`, `schema_fail`) to rank the highest-waste failure modes.

## CLI Usage / 命令行用法

```bash
python -m src.token_retry_cost --list-tools
python -m src.token_retry_cost --tool model_retry_amplification --args '{"monthly_tasks":100000,"base_cost_per_call_usd":0.02,"failure_rate_pct":15,"max_retries":3}'
```

## Testing / 测试

```bash
python -m pytest -q
```
