# Unit & FX Calculator · 单位汇率安全计算器

Pure-Python 3.12 stdlib safe AST arithmetic calculator, physical unit converter, and offline reference FX currency converter.

纯 Python 3.12 标准库实现的 AST 安全数学计算器、物理单位换算器及离线参考汇率计算器。

Homepage: [SuperAI Plugins](https://superai.fan) · Source: [SuperAI Open-Source Community](https://github.com/superai-fan)

## Features / 功能特性

- Safe AST-walked arithmetic expression engine with zero dynamic code execution, bounded exponents, and allowlisted math functions (`sqrt`, `sin`, `cos`, `tan`, `log`, `log10`, `exp`, `floor`, `ceil`, `abs`, `round`, `min`, `max`, `factorial`).
- Physical unit conversion across length, mass, temperature, binary/decimal storage, and time.
- Offline reference FX converter supporting 13 major currencies with optional caller-provided custom rates.

- 基于抽象语法树的安全表达式求值，杜绝动态代码执行，内置指数与阶乘上限保护。
- 支持长度、质量、温度、二进制/十进制存储容量、时间五大类单位换算。
- 内置 13 种主要货币的离线参考汇率表，并支持传入自定义汇率覆盖。

## MCP / SuperAI Tools

- `calc_math`: Compute a numeric expression safely via AST traversal.
- `convert_unit`: Convert a value between compatible physical units.
- `convert_currency`: Convert an amount using offline static reference rates or custom overrides.

## CLI Usage / 命令行用法

```bash
python -m src.unit_fx_calculator --list-tools
python -m src.unit_fx_calculator --tool calc_math --args '{"expression":"sqrt(144) + 2**5"}'
```

## Python API Example / Python API 示例

```python
from src import handle_tool

res = handle_tool("convert_unit", {"value": 100, "from_unit": "C", "to_unit": "F"})
print(res["result"]["value"])  # 212.0
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
