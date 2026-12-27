# Reserved vs On-Demand Cloud Commit Advisor / 包年预留与按需算力配比优化器

`superai-cloud-commit-opt` is a pure Python stdlib MCP plugin for optimizing 1-year and 3-year cloud commitment / reserved-instance coverage from hourly utilization curves, quantifying savings vs. idle waste and break-even payback months.

`superai-cloud-commit-opt` 是一个纯 Python 标准库实现的 MCP 插件，用于根据小时级利用率曲线优化 1 年期与 3 年期预留/承诺用量覆盖率，量化节省收益、闲置浪费与回本周期。

## Tools / 工具列表

1. **`optimize_commitment_coverage`** — Sweep candidate commitment levels against an hourly usage curve to find the minimum-cost reserved capacity, reporting utilization %, idle waste %, and savings vs. pure on-demand.
   - 扫描候选承诺水平，求解相对纯按需最低成本的预留容量、利用率、闲置率与节省比例。
2. **`compare_term_options`** — Compare on-demand, 1-year commitment, and 3-year commitment options (including optional upfront fees) across the same hourly usage trace.
   - 横向对比纯按需、1 年期与 3 年期承诺方案（支持预付款折算）的总成本与节省率。
3. **`calculate_commit_breakeven`** — Compute the minimum hourly utilization fraction needed for a reserved instance or savings plan to beat on-demand pricing, plus upfront payback months.
   - 计算预留实例盈亏平衡所需的最低利用率及预付款回本月份。
4. **`analyze_utilization_profile`** — Summarize an hourly usage curve into min/median/p90/max, baseload ratio, peak-to-average ratio, and commit-readiness rating.
   - 统计利用率曲线的基荷占比、峰均比与分位数，输出承诺购买就绪度评级。

## CLI Usage / 命令行用法

```bash
python -m src.cloud_commit_opt --list-tools

python -m src.cloud_commit_opt --tool calculate_commit_breakeven --args '{"on_demand_hourly_usd":4.0,"reserved_hourly_usd":2.4,"upfront_usd":1000}'
```

## Testing / 测试

```bash
python -m pytest -q
```

## Security & Privacy / 安全与隐私

- 100% Python 3.12 stdlib, zero external dependencies, zero network access.
- Executes locally on caller-provided hourly utilization data.
