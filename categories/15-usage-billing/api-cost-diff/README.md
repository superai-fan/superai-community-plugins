# Model Price-Sheet Change & Impact Differ / 大模型价目表变动与账单影响测算器

`superai-api-cost-diff` is a pure Python stdlib MCP plugin for diffing old vs. new LLM pricing sheets against historical usage mixes, pinpointing major cost movers, ranking cheaper equivalent models, and calculating break-even migration ratios.

`superai-api-cost-diff` 是一个纯 Python 标准库实现的 MCP 插件，用于对比新旧大模型价目表在历史用量结构下的账单变化，识别主要成本变动项并测算模型迁移盈亏平衡点。

## Tools / 工具列表

1. **`diff_price_sheets`** — Compare old vs. new per-1M input/output/cache prices across models, flagging additions, removals, price hikes, and cuts.
   - 对比新旧价目表的输入/输出/缓存单价，识别新增、下架、涨价与降价条目。
2. **`project_bill_impact`** — Replay historical usage records under both old and new price sheets, ranking top USD movers and computing net monthly/annual delta.
   - 在历史用量明细上回放新旧价目表，按影响金额排序并输出月度与年度净变动。
3. **`find_migration_candidates`** — Match each model's historical token mix against alternative SKUs to surface cost-saving replacements and savings %.
   - 针对每个模型的输入输出比例匹配更低成本替代模型并输出节省比例。
4. **`compute_migration_breakeven`** — Calculate the minimum traffic migration share needed to offset a one-time evaluation/migration engineering cost within a payback window.
   - 计算在目标回本周期内覆盖一次性迁移评测成本所需的最低流量迁移比例。

## CLI Usage / 命令行用法

```bash
python -m src.api_cost_diff --list-tools

python -m src.api_cost_diff --tool diff_price_sheets --args '{"old_sheet":{"m1":{"input_per_1m":3.0,"output_per_1m":15.0}},"new_sheet":{"m1":{"input_per_1m":2.5,"output_per_1m":12.0}}}'
```

## Testing / 测试

```bash
python -m pytest -q
```

## Security & Privacy / 安全与隐私

- 100% Python 3.12 stdlib, zero external dependencies, zero network access.
- Executes locally on caller-supplied price sheets and usage histories.
