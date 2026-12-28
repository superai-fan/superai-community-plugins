# Print-Ready Invoice & Quote HTML Engine / 可打印报价单与对账单排版引擎

**Plugin ID:** `superai-invoice-pdf-html`  
**Category:** 文档与渲染  
**Execution Mode:** `cloud_mcp`  
**License:** MIT

## Overview / 简介

Pure Python 3.12 standard-library billing document engine powered by `decimal.Decimal` precision: calculates line-item subtotals, discounts, taxes, and grand totals; audits claimed invoice totals for arithmetic mismatches; renders zero-CDN, A4 print-CSS self-contained HTML invoices, quotes, and purchase orders with English, Chinese, or bilingual headers; and emits compact Markdown summaries.

纯 Python 3.12 标准库实现的财务单据排版引擎，采用 `decimal.Decimal` 精确核算行项目小计、行/整单折扣、税额与合计，校验已填报单据的算术一致性，渲染零外链、支持 `@media print` A4 分页的 HTML 发票/报价单/采购单（支持英文、中文与双语表头）以及精简 Markdown 汇总。

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `calculate_invoice_totals` | Compute exact Decimal subtotals, discounts, taxes, shipping, and grand total. | 精确核算行项目小计、折扣、税额、运费与总金额。 |
| `verify_invoice_arithmetic` | Audit claimed invoice totals against exact recomputed values. | 核验单据填报的小计、税额与总计是否存在算术偏差。 |
| `render_invoice_html` | Render a zero-CDN print-ready HTML invoice, quote, or purchase order. | 渲染零外链、支持打印排版的 HTML 发票、报价单或采购单。 |
| `format_invoice_summary` | Produce a compact Markdown billing summary for records or review. | 生成便于归档与核对的精简 Markdown 账单摘要。 |

## CLI Usage / 命令行用法

```bash
python -m src.invoice_pdf_html --list-tools

python -m src.invoice_pdf_html --tool calculate_invoice_totals --args '{"currency":"USD","tax_rate":0.08,"items":[{"description":"Cloud Plan","qty":2,"unit_price":"150.00"}]}'
```

## Testing / 测试

```bash
python -m pytest -q
```
