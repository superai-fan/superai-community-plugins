# Multi-Dimension Spend Variance Bridge (`cost-spike-rca`)

Bilingual FinOps variance-bridge engine that decomposes period-over-period cloud and AI spend changes into exact reconciling effects (new tenants, churned tenants, volume, rate/price, and model/tier mix) with a standalone zero-CDN SVG waterfall chart.

多维云账单环比波动归因瀑布分析器：将两期账单差额精确归因到新增租户、流失租户、用量规模、单价调整与模型结构偏移五个正交因素，并输出对账表与纯 SVG 瀑布图。

## Tools / 工具列表

1. **`decompose_spend_variance`** (`拆解两期账单环比波动因子`): Performs exact additive variance decomposition into `new_tenants`, `churned_tenants`, `volume_effect`, `price_effect`, and `mix_effect` reconciling baseline to current total.
2. **`rank_root_cause_drivers`** (`排序核心涨跌归因维度`): Ranks individual `(tenant, service/model)` line items by absolute and percentage contribution to the bill spike with primary driver classification.
3. **`render_waterfall_svg`** (`渲染零依赖 SVG 归因瀑布图`): Produces a clean standalone zero-CDN SVG waterfall bridge chart illustrating baseline, positive/negative drivers, and current period total.
4. **`aggregate_variance_by_dimension`** (`按指定维度聚合账单差额`): Groups baseline, current, and variance deltas by `tenant`, `model`, or `region` for executive FinOps reviews.

## CLI Usage / 命令行用法

```bash
python -m src.cost_spike_rca --list-tools
python -m src.cost_spike_rca --tool decompose_spend_variance --args '{"baseline":[{"tenant":"a","model":"m1","units":100,"unit_price":1.0}],"current":[{"tenant":"a","model":"m1","units":150,"unit_price":1.2}]}'
```

## Testing / 测试

```bash
python -m pytest -q
```
