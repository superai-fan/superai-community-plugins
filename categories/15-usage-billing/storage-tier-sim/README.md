# Hot/Warm/Cold Data Lifecycle Cost Simulator / 冷热分层存储生命周期成本模拟器

`superai-storage-tier-sim` is a pure Python stdlib MCP plugin for simulating object age lifecycles across `hot`, `warm`, and `cold` storage tiers, accounting for transition fees, retrieval fees, minimum-duration rules, and early-deletion penalties.

`superai-storage-tier-sim` 是一个纯 Python 标准库实现的 MCP 插件，用于仿真对象在热、温、冷三层存储间的生命周期演进，综合计算转存费、取回费、最低存储期与提前删除惩罚并求解最优转存天数。

## Tools / 工具列表

1. **`simulate_object_lifecycle`** — Compute lifetime storage, transition, retrieval, and early-deletion charges for an object cohort over a retention horizon.
   - 计算一批对象在指定留存期内跨热/温/冷层的存储、转存、取回与提前删除总费用。
2. **`find_optimal_transition_days`** — Sweep `(hot_to_warm_day, warm_to_cold_day)` combinations to find the lowest-cost lifecycle schedule vs. hot-only baseline.
   - 扫描热转温与温转冷天数阈值，求解相对全热存成本最低的生命周期策略。
3. **`calculate_early_deletion_penalty`** — Calculate the pro-rata early-deletion fee when objects in `warm` (30d min) or `cold` (90d/180d min) tiers are deleted or overwritten before minimum duration expires.
   - 计算温/冷层对象未满最低留存期即被删除或覆盖时产生的提前删除违约金。
4. **`compare_retention_policies`** — Compare lifetime cost across multiple candidate retention/archival policies side-by-side.
   - 横向对比多套候选留存与归档策略的生命周期总成本与节省幅度。

## CLI Usage / 命令行用法

```bash
python -m src.storage_tier_sim --list-tools

python -m src.storage_tier_sim --tool calculate_early_deletion_penalty --args '{"tier":"cold","deleted_gb":1000,"days_stored":25}'
```

## Testing / 测试

```bash
python -m pytest -q
```

## Security & Privacy / 安全与隐私

- 100% Python 3.12 stdlib, zero external dependencies, zero network access.
- Executes locally on caller-supplied lifecycle assumptions.
