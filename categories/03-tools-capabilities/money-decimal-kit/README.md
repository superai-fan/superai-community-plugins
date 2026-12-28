# Exact Decimal Money Kit / 高精度财务 Decimal 计算器

Pure-Python 3.12 stdlib exact `decimal.Decimal` financial arithmetic toolkit avoiding binary floating-point drift, with zero external dependencies and zero network calls.
纯 Python 3.12 标准库高精度 `Decimal` 财务计算插件，彻底消除浮点精度误差，零外部依赖、零联网调用。

- Homepage: <https://superai.fan>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **ISO-4217 Currency Rounding**: Rounds monetary amounts accurately using `HALF_UP`, `HALF_EVEN`, `DOWN`, or `UP` respecting currency minor units (`JPY`=0, `USD`/`EUR`/`CNY`=2, `KWD`=3).
  **标准货币舍入**：按 ISO-4217 最小货币单位执行无误差舍入。
- **Largest-Remainder Splitting**: Splits bills or revenue pools equally or by arbitrary weights guaranteeing the rounded shares sum to the exact total cent.
  **最大余额法分账**：支持均分或按权重分账，确保分账总额严丝合缝。
- **FX Conversion & VAT Math**: Converts amounts through caller-supplied FX rate tables (via base currency) and computes tax-inclusive/tax-exclusive net/tax/gross breakdowns.
  **汇率换算与税费计算**：支持自定义汇率表跨币种换算与含税/未税反向拆解。
- **Loan Amortization Schedules**: Generates exact payment-by-payment principal, interest, and remaining-balance schedules for equal-payment or equal-principal loans.
  **贷款摊还计划**：生成逐期本金、利息、余额明细与总利息汇总。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `money_round_calc` | Sum, subtract, multiply, divide, and round exact Decimal monetary values. |
| `split_amount` | Split an exact total across shares or weights using the largest-remainder method. |
| `convert_currency` | Convert a monetary amount across currencies using an offline rate table. |
| `calc_tax_vat` | Compute net, tax, and gross amounts for tax-exclusive or tax-inclusive pricing. |
| `amortize_loan` | Generate an exact loan amortization schedule (equal_payment or equal_principal). |

## CLI Usage / 命令行用法

```bash
python -m src.money_decimal_kit --list-tools
python -m src.money_decimal_kit --tool split_amount --args '{"total": "100.00", "currency": "USD", "shares": 3}'
```

## Python API Example / Python 调用示例

```python
from src.money_decimal_kit import handle_tool

out = handle_tool("calc_tax_vat", {"amount": "113.00", "tax_rate": "0.13", "inclusive": True, "currency": "CNY"})
print(out["ok"], out["result"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
