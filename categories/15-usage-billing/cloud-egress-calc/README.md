# Cloud Storage & Egress Cost Modeler / 云存储与流量出口成本建模器

`superai-cloud-egress-calc` is a pure Python stdlib MCP plugin for modeling cloud object storage tiers, lifecycle transitions to infrequent/archive storage, replication overhead, tiered egress fees, and multi-month growth forecasts.

`superai-cloud-egress-calc` 是一个纯 Python 标准库实现的 MCP 插件，用于建模对象存储冷热分层、生命周期转存、跨区复制费用、阶梯出口流量曲线及多月增长预测。

## Tools / 工具列表

1. **`estimate_storage_bill`** — Calculate monthly storage, request, retrieval, and cross-region replication charges across `standard`, `infrequent`, `archive`, and `deep_archive` tiers.
   - 计算标准、低频、归档与深度归档层的存储、请求、取回与跨区复制费用。
2. **`calculate_tiered_egress`** — Apply progressive GB pricing brackets and optional CDN offload ratio to compute internet egress fees vs. origin-direct baseline.
   - 按阶梯单价计算公网出口流量费用，并对比接入 CDN 缓存分流后的节省幅度。
3. **`optimize_lifecycle_policy`** — Compare hot-only storage against a lifecycle transition policy (standard → infrequent → archive) including early-deletion and transition request fees.
   - 对比全热存与分层生命周期策略的月度总成本，包含转存请求费与最低存储期惩罚。
4. **`forecast_growth_curve`** — Project month-by-month storage accumulation, egress spend, and cumulative TCO over a multi-month horizon with compound growth.
   - 按复合增长率预测多月存储累积量、出口流量费用与累计总拥有成本（TCO）。

## CLI Usage / 命令行用法

```bash
python -m src.cloud_egress_calc --list-tools

python -m src.cloud_egress_calc --tool calculate_tiered_egress --args '{"monthly_egress_gb":25000,"cdn_offload_ratio":0.6}'
```

## Testing / 测试

```bash
python -m pytest -q
```

## Security & Privacy / 安全与隐私

- 100% Python 3.12 stdlib, zero external dependencies, zero network calls.
- Runs locally on caller-supplied capacity and pricing assumptions.
