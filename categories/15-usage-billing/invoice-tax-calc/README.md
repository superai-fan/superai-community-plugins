# Multi-Region VAT/GST Invoice Tax Calculator / 多区域增值税与跨币种账单计税器

`superai-invoice-tax-calc` is a pure Python stdlib MCP plugin for exact `Decimal` invoice tax calculation across VAT/GST jurisdictions: inclusive/exclusive tax extraction, banker's (`half_even`) and standard (`half_up`) rounding, B2B reverse-charge rules, and FX currency conversion.

`superai-invoice-tax-calc` 是一个纯 Python 标准库实现的 MCP 插件，基于 `Decimal` 执行多区域含税/不含税 VAT/GST 计算、银行家/四舍五入舍入、B2B 反向征收与跨币种换算。

## Tools / 工具列表

1. **`calculate_line_tax`** — Compute net, tax, and gross totals for invoice line items in `exclusive` or `inclusive` mode with `half_up` or `half_even` rounding.
   - 计算含税或不含税明细行的净额、税额与总额，支持四舍五入与银行家舍入。
2. **`calculate_regional_invoice`** — Look up indicative regional VAT/GST rates (e.g., `DE`, `FR`, `GB`, `SG`, `JP`, `AU`, `CN`, `US-ZERO`), apply B2B reverse-charge logic, and emit tax summary breakdowns.
   - 依据区域税率表与 B2B 反向征收规则生成完整发票税务汇总。
3. **`convert_invoice_currency`** — Convert invoice line totals across currencies using caller-supplied FX rates, checking penny reconciliation after rounding.
   - 使用指定汇率完成发票多币种折算并检验舍入后尾差。
4. **`compare_rounding_modes`** — Diff `half_up` vs. `half_even` rounding totals across a batch of invoice lines to surface rounding drift.
   - 对比 `half_up` 与 `half_even` 两种舍入策略在批量行项目上的尾差。

## CLI Usage / 命令行用法

```bash
python -m src.invoice_tax_calc --list-tools

python -m src.invoice_tax_calc --tool calculate_regional_invoice --args '{"region":"DE","lines":[{"description":"API Usage","amount":100.0}],"b2b_valid_tax_id":false}'
```

## Testing / 测试

```bash
python -m pytest -q
```

## Security & Privacy / 安全与隐私

- 100% Python 3.12 stdlib, zero external dependencies, zero network access.
- Executes locally using exact `Decimal` arithmetic; illustrative tax rates only (verify with your tax advisor for production filing).
