# Multi-User Monthly Token Pool Simulator / 多用户月度 Token 额度池消费模拟器

`superai-token-budget-sim` is a pure Python stdlib MCP plugin running deterministic Monte Carlo simulations of shared org token pools across bursty user populations, rollover rules, and soft-warning thresholds.

`superai-token-budget-sim` 是一个纯 Python 标准库实现的 MCP 插件，用于对共享组织 Token 额度池进行确定性蒙特卡洛仿真，评估突发消费、月度结转规则、软告警触发率与超额耗尽概率。

## Tools / 工具列表

1. **`simulate_token_pool`** — Run seeded Monte Carlo trials of monthly multi-user token consumption against a shared pool, returning p50/p90/p95/p99 demand, exhaustion probability, and soft-warning hit rate.
   - 执行可复现的蒙特卡洛仿真，输出 P50/P90/P95/P99 用量分位、耗尽概率与告警触发率。
2. **`evaluate_rollover_policy`** — Simulate multi-month pool carry-over with optional rollover ratio and max-banked cap, comparing waste and stockout frequency.
   - 仿真跨月结转比例与结转封顶策略下的浪费率与断供频次。
3. **`size_pool_for_confidence`** — Binary-search or quantile-select the minimum shared token pool needed to stay within budget at target confidence (e.g., 95% / 99%).
   - 反推满足指定置信度（如 95%/99%）不超额的最小共享额度池容量。
4. **`compare_pooled_vs_per_user`** — Quantify the statistical multiplexing savings of pooling tokens across users versus fixed per-seat allocations.
   - 对比共享池与人均固定额度两种分配模式的所需总额度与节省比例。

## CLI Usage / 命令行用法

```bash
python -m src.token_budget_sim --list-tools

python -m src.token_budget_sim --tool simulate_token_pool --args '{"user_count":50,"avg_tokens_per_user":100000,"pool_tokens":6000000,"burst_cv":0.8,"trials":500,"seed":42}'
```

## Testing / 测试

```bash
python -m pytest -q
```

## Security & Privacy / 安全与隐私

- 100% Python 3.12 stdlib, zero external dependencies, zero network access.
- Executes locally with deterministic seeded PRNG (`random.Random`).
