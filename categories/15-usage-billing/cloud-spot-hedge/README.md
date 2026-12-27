# Spot vs On-Demand Fallback Cost Modeler / 竞价实例与按需回退成本建模器

`superai-cloud-spot-hedge` is a pure Python stdlib MCP plugin for modeling spot-instance preemption risks, checkpoint/restart overhead, and automatic on-demand fallback hedging mixes.

`superai-cloud-spot-hedge` 是一个纯 Python 标准库实现的 MCP 插件，用于建模竞价实例抢占中断率、检查点恢复损耗以及自动按需回退配比，测算风险调整后的真实算力成本。

## Tools / 工具列表

1. **`model_effective_spot_cost`** — Compute true risk-adjusted cost per useful compute hour accounting for preemption probability, wasted work since last checkpoint, and restart overhead.
   - 计算考虑抢占率、重算浪费与冷启恢复耗时后的真实单位有效计算成本。
2. **`optimize_hedge_mix`** — Sweep spot vs. on-demand capacity ratios meeting availability/SLA targets to minimize blended risk-adjusted fleet cost.
   - 在可用性与 SLA 约束下扫描竞价/按需混合比例，求解最低风险调整总成本。
3. **`compare_checkpoint_intervals`** — Find the optimal checkpoint interval balancing periodic snapshot overhead against lost compute on preemption.
   - 对比不同检查点周期的快照写入开销与抢占回滚损失，找出最优间隔。
4. **`solve_breakeven_preemption`** — Calculate the maximum hourly preemption rate at which spot instances still beat on-demand pricing.
   - 反推竞价实例仍优于按需定价所能承受的最高小时抢占率。

## CLI Usage / 命令行用法

```bash
python -m src.cloud_spot_hedge --list-tools

python -m src.cloud_spot_hedge --tool model_effective_spot_cost --args '{"spot_hourly_usd":1.2,"on_demand_hourly_usd":3.2,"preemptions_per_hour":0.15,"checkpoint_interval_minutes":15,"restart_minutes":3}'
```

## Testing / 测试

```bash
python -m pytest -q
```

## Security & Privacy / 安全与隐私

- 100% Python 3.12 stdlib, zero external dependencies, zero network access.
- Executes locally on caller-provided instance pricing and reliability assumptions.
