# SaaS Pricing Tier Coherence & Margin QA / SaaS 定价档位阶梯合理性与毛利审计器

`superai-price-page-audit` is a pure Python stdlib MCP plugin that audits SaaS pricing pages and plan tables for unit-price inversions, steep price-jump cliffs, gross-margin floor violations, annual discount parity, and anchor-tier balance.

`superai-price-page-audit` 是一个纯 Python 标准库实现的 MCP 插件，用于审计 SaaS 定价表的单价倒挂、价格跃升断层、毛利底线违例、年付折扣一致性以及锚点档位均衡度。

## Tools / 工具列表

1. **`audit_tier_coherence`** — Check ordered pricing tiers for unit-price inversions (higher tier costing more per unit), price decreases, and excessive jump multiples.
   - 检测更高档位单位成本反而更贵的倒挂问题以及过陡的价格跳跃。
2. **`audit_tier_margins`** — Evaluate each tier's gross margin against a target floor (accounting for payment fees and estimated COGS per unit/seat).
   - 核验各档位毛利率是否跌破目标底线（含支付手续费与预估成本）。
3. **`check_annual_discount_parity`** — Verify that annual-billing prices offer consistent discount percentages across tiers (no deceptive or inverted annual savings).
   - 校验各套餐年付价格折扣率是否一致，排查虚假或倒挂的年付优惠。
4. **`score_pricing_page`** — Run coherence, margin, and annual-discount checks together into a unified 0–100 pricing-page health scorecard.
   - 联合执行阶梯合理性、毛利与年付折扣检查，输出 0–100 健康评分与修复建议。

## CLI Usage / 命令行用法

```bash
python -m src.price_page_audit --list-tools

python -m src.price_page_audit --tool audit_tier_coherence --args '{"tiers":[{"name":"starter","monthly_price_usd":20,"included_units":1000},{"name":"pro","monthly_price_usd":60,"included_units":4000}]}'
```

## Testing / 测试

```bash
python -m pytest -q
```

## Security & Privacy / 安全与隐私

- 100% Python 3.12 stdlib, zero external dependencies, zero network access.
- Executes locally on caller-supplied pricing tables.
