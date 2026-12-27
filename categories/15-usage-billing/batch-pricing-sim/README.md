# Sync vs Batch LLM Pricing Simulator / 同步与批处理推理计费模拟器

`superai-batch-pricing-sim` is a pure Python stdlib MCP plugin for comparing realtime, batch, prompt-cached, and off-peak LLM pricing modes, evaluating latency-SLA trade-offs, and solving optimal workload splits.

`superai-batch-pricing-sim` 是一个纯 Python 标准库实现的 MCP 插件，用于对比同步实时、批处理、前缀缓存与错峰推理计费模式，生成时延 SLA 权衡矩阵并求解最优负载拆分方案。

## Tools / 工具列表

1. **`compare_pricing_modes`** — Calculate monthly and annual costs for a workload across `realtime`, `realtime_cached`, `off_peak`, `batch`, and `batch_cached` tiers with savings vs. realtime baseline.
   - 计算指定负载在实时、实时缓存、错峰、批处理及批处理+缓存模式下的月/年成本与节省比例。
2. **`build_sla_tradeoff_matrix`** — Evaluate candidate workloads with distinct latency SLA deadlines against eligible execution modes, reporting optimal cost and SLA compliance.
   - 按不同任务的时延 SLA 约束匹配合规推理档位，输出成本与时延权衡矩阵。
3. **`solve_breakeven_split`** — Sweep batch/off-peak workload ratios (`0%..100%`) to find the minimum-cost split meeting a target average turnaround SLA and optional monthly budget cap.
   - 扫描批处理/错峰分流比例，求解满足平均周转 SLA 与月预算上限的最优拆分比例。
4. **`simulate_hourly_offpeak`** — Map a 24-hour request distribution against peak vs. off-peak pricing windows and simulate deferring eligible traffic to off-peak hours.
   - 将 24 小时请求分布映射到峰谷电价式窗口，仿真延迟非紧急任务至错峰时段后的节省收益。

## CLI Usage / 命令行用法

```bash
python -m src.batch_pricing_sim --list-tools

python -m src.batch_pricing_sim --tool compare_pricing_modes --args '{"monthly_requests":200000,"avg_input_tokens":1200,"avg_output_tokens":400,"input_cost_per_1m":3.0,"output_cost_per_1m":15.0,"cache_hit_ratio":0.5}'
```

## Testing / 测试

```bash
python -m pytest -q
```

## Security & Privacy / 安全与隐私

- 100% Python 3.12 stdlib, zero external dependencies, zero network access.
- All pricing simulations execute locally on caller-provided workload specs.
