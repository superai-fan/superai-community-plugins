# Units Finance IRR / 金融投资与收益计算器

Pure-Python offline financial and portfolio analytics toolkit covering NPV/IRR, irregular-date XIRR, CAGR, Sharpe/Sortino ratios, maximum drawdown, Kelly criterion sizing, and bond pricing/YTM/duration/convexity.

纯 Python 离线金融与投资组合计算工具箱，提供 NPV/IRR、不定期现金流 XIRR、CAGR、夏普/索提诺比率、最大回撤、凯利公式仓位计算，以及债券定价、到期收益率 YTM、久期与凸性分析。

## Features / 核心功能

- **NPV & IRR (`npv_irr`)**: Periodic Net Present Value, safeguarded Internal Rate of Return solver, simple/discounted payback period, and profitability index.
- **XIRR (`xirr_calc`)**: Irregular-date XNPV and XIRR over ISO `YYYY-MM-DD` cash-flow schedules using ACT/365F day count.
- **Portfolio Risk (`portfolio_risk`)**: Compute CAGR, annualized volatility, Sharpe ratio, Sortino ratio, and peak-to-trough max drawdown from return series or equity curves.
- **Kelly Criterion (`kelly_fraction`)**: Discrete win-probability/odds Kelly sizing or continuous mean/variance Kelly with half/quarter-Kelly presets.
- **Bond Metrics (`bond_metrics`)**: Fixed-coupon bond price from yield, YTM solver from market price, Macaulay duration, modified duration, and convexity.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `npv_irr` | Periodic NPV, IRR, payback, and profitability index | 计算周期性 NPV、IRR、回收期与盈利指数 |
| `xirr_calc` | Irregular-date XNPV and XIRR (ACT/365F) | 计算不规则日期现金流 XNPV 与 XIRR |
| `portfolio_risk` | CAGR, Sharpe, Sortino, and max drawdown | 计算 CAGR、夏普/索提诺比率与最大回撤 |
| `kelly_fraction` | Discrete or continuous Kelly optimal bet fraction | 计算离散或连续凯利最优仓位比例 |
| `bond_metrics` | Bond price, YTM, Macaulay/modified duration, convexity | 计算债券价格、YTM、久期与凸性 |

## CLI Usage / 命令行用法

```bash
python -m src.units_finance_irr --list-tools
python -m src.units_finance_irr --tool npv_irr --args '{"cashflows": [-1000, 300, 420, 680], "discount_rate": 0.1}'
```

## Python API Example / Python 调用示例

```python
from src.units_finance_irr import handle_tool

res = handle_tool("npv_irr", {"cashflows": [-1000, 400, 400, 400], "discount_rate": 0.08})
print(res["result"]["irr"])  # ~0.09701
```

## License / 许可证

MIT License. Copyright (c) 2026 SuperAI Open-Source Community.
