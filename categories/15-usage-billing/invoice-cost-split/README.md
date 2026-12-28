# Invoice Cost Splitter / 账单分摊核算器

[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](https://github.com/superai-fan)

- **Plugin ID**: `superai-invoice-cost-split`
- **Category**: `用量与计费`
- **Execution Mode**: `cloud_mcp`
- **Compatibility**: `superai`, `mcp`, `dsh`
- **Homepage**: [https://superai.fan/plugins/invoice-cost-split](https://superai.fan/plugins/invoice-cost-split)

## Overview / 概述

**Invoice Cost Splitter** allocates shared AI bills across teams and departments using pure Python 3.12 stdlib. It supports `proportional`, `seat`, `usage`, and `tiered` allocation rules, applies discounts, credits, and tax rates, enforces cent-exact reconciliation via largest-remainder rounding, and generates RFC-4180 CSV and Markdown chargeback statements.

**账单分摊核算器**基于纯 Python 3.12 标准库，支持按比例（`proportional`）、按席位（`seat`）、按用量（`usage`）和阶梯（`tiered`）四种分摊规则，自动计算折扣、抵扣金与税费，采用最大余数法实现精确到分（0.01）的严格对账，并输出 CSV 与 Markdown 内部结算单。

## Features / 核心功能

- Four allocation methods: `proportional`, `seat`, `usage`, and `tiered` (progressive brackets).
- Pre-tax discount/credit adjustments and configurable tax rate with full reconciliation check.
- Largest-remainder cent allocation so team shares always sum exactly to the invoice total.
- Ready-to-export CSV and Markdown chargeback statements plus rule validation linter.

## MCP / DSH / SuperAI Tools

| Tool Name | Purpose |
|---|---|
| `allocate_invoice_costs` | Split an AI invoice across teams with tax/discount adjustments and exact reconciliation. |
| `render_chargeback_statement` | Generate CSV and Markdown chargeback statements from an allocation result or raw inputs. |
| `validate_allocation_rules` | Check team weights, rule completeness, discount/tax bounds, and potential drift. |

## CLI Usage / 命令行用法

```bash
python src/invoice_cost_split.py --list-tools
python src/invoice_cost_split.py --tool allocate_invoice_costs --args '{"subtotal":1000,"tax_rate":0.06,"method":"usage","teams":[{"name":"core","usage":600},{"name":"ops","usage":400}]}'
```

## Python API Example / Python 调用示例

```python
from src.invoice_cost_split import handle_tool

res = handle_tool("render_chargeback_statement", {
    "invoice_id": "INV-2026-01",
    "subtotal": 1200.0,
    "discount_amount": 100.0,
    "tax_rate": 0.08,
    "method": "seat",
    "teams": [{"name": "eng", "seats": 8}, {"name": "product", "seats": 4}],
})
print(res["result"]["markdown"])
```

## License / 许可证

Released under the MIT License. Maintained by the [SuperAI Open-Source Community](https://github.com/superai-fan) ([https://superai.fan](https://superai.fan)).
