# Provider Usage vs Invoice Reconciler / 模型账单与用量明细自动对账器

`superai-bill-reconcile-kit` is a pure Python stdlib MCP plugin using exact `Decimal` arithmetic to reconcile raw AI provider usage logs against vendor invoice line items, detecting rate discrepancies, quantity mismatches, rounding drift, duplicate SKUs, and missing promotional/commitment credits.

`superai-bill-reconcile-kit` 是一个纯 Python 标准库实现的 MCP 插件，基于 `Decimal` 精确计算核对原始用量日志与供应商发票明细，自动发现费率偏差、用量不符、舍入漂移、重复 SKU 和遗漏抵扣项。

## Tools / 工具列表

1. **`reconcile_usage_and_invoice`** — Aggregate usage logs by SKU and compare quantity, unit rate, and subtotal against invoice lines, classifying variances into `rate_mismatch`, `quantity_mismatch`, `rounding_drift`, `unbilled_usage`, and `unexplained_charge`.
   - 按 SKU 聚合用量并逐项对比发票金额与费率，精准归类偏差类型。
2. **`detect_duplicate_invoice_lines`** — Detect exact or near-duplicate SKU billing lines covering overlapping periods or identical amounts/quantities.
   - 识别周期重叠或数量金额完全一致的重复计费行项目。
3. **`verify_credit_applications`** — Check expected promotional, free-tier, or committed-use credits against actual invoice discount lines and compute unapplied credit variance.
   - 校验促销抵扣、免费额度与承诺用量折扣是否正确入账，计算未抵扣金额。
4. **`generate_dispute_packet`** — Produce a structured vendor dispute summary listing evidence-backed overcharges, duplicate lines, and missing credits with total disputed USD.
   - 生成结构化争议申诉摘要，汇总待申诉明细与总争议金额。

## CLI Usage / 命令行用法

```bash
python -m src.bill_reconcile_kit --list-tools

python -m src.bill_reconcile_kit --tool detect_duplicate_invoice_lines --args '{"invoice_lines":[{"sku":"tok_in","quantity":1000,"unit_rate":0.003,"amount_usd":3.0},{"sku":"tok_in","quantity":1000,"unit_rate":0.003,"amount_usd":3.0}]}'
```

## Testing / 测试

```bash
python -m pytest -q
```

## Security & Privacy / 安全与隐私

- 100% Python 3.12 stdlib, zero external dependencies, zero network access.
- All reconciliation executes locally on caller-supplied billing JSON.
