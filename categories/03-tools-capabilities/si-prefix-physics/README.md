# SI/IEC Unit & Dimensional Analyzer / SI/IEC 单位换算与量纲分析器

Pure-Python 3.12 stdlib dimensional-analysis engine, compound-unit converter, SI/IEC prefix translator, and uncertainty propagator with zero external dependencies and zero network calls.
纯 Python 3.12 标准库量纲分析、复合单位换算、SI/IEC 前缀转换与误差传播插件，零外部依赖、零联网调用。

- Homepage: <https://superai.fan>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Compound Dimensional Analysis**: Parses products, quotients, and powers (`kg*m/s^2`, `W*s`, `kN*m`) into the 7 SI base dimensions `[M, L, T, I, Theta, N, J]` and verifies equation balance.
  **复合量纲校验**：解析幂次与乘除复合单位并验证方程量纲一致性。
- **Exact Unit Conversion**: Converts compatible compound quantities (force, energy, power, pressure, frequency, data rates, storage) and catches dimensional mismatches.
  **精准单位换算**：自动换算兼容单位并拦截量纲不匹配错误。
- **SI & IEC Prefix Translation**: Converts decimal SI prefixes (`n`, `u`, `m`, `k`, `M`, `G`, `T`, `P`) and binary IEC prefixes (`Ki`, `Mi`, `Gi`, `Ti`, `Pi`) seamlessly.
  **SI/IEC 前缀互转**：支持字节存储与科学数量级无缝切换。
- **Uncertainty Propagation**: Propagates quadrature (`RSS`) and worst-case linear uncertainty bounds for addition, subtraction, multiplication, division, and powers.
  **不确定度传播**：支持方和根与最坏情况误差区间计算。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `parse_unit` | Parse a compound unit expression into SI base dimensions and scale factor. |
| `check_dimensions` | Verify whether two compound unit expressions have identical SI dimensions. |
| `convert_quantity` | Convert a numeric value between compatible compound units or SI/IEC prefixes. |
| `convert_prefix` | Convert between SI decimal (`kB`/`MB`/`GB`) and IEC binary (`KiB`/`MiB`/`GiB`) prefixes. |
| `propagate_uncertainty` | Propagate measurement uncertainties for `add`, `subtract`, `multiply`, `divide`, or `power`. |

## CLI Usage / 命令行用法

```bash
python -m src.si_prefix_physics --list-tools
python -m src.si_prefix_physics --tool check_dimensions --args '{"left": "kg*m/s^2", "right": "N"}'
```

## Python API Example / Python 调用示例

```python
from src.si_prefix_physics import handle_tool

out = handle_tool("convert_quantity", {"value": 2.5, "from_unit": "kW*h", "to_unit": "MJ"})
print(out["ok"], out["result"]["value"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
