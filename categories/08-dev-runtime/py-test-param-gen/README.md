# Pytest Parametrize Skeleton Generator / Pytest 参数化边界用例生成器

Pure-Python 3.12 stdlib AST tool that converts typed Python function signatures into `@pytest.mark.parametrize` boundary-test skeletons.
纯 Python 3.12 标准库 AST 工具，基于函数签名与类型注解生成 `@pytest.mark.parametrize` 边界测试骨架。

- Homepage: <https://superai.fan/plugins/py-test-param-gen>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Signature Extraction**: Parses positional, keyword-only, default, and return annotations from Python functions and methods via `ast`.
  **签名解析**：提取位置参数、关键字参数、默认值与返回类型注解。
- **Type-Aware Edge Matrix**: Maps `int`, `float`, `str`, `bool`, `list`, `dict`, `set`, `bytes`, and `Optional` / `X | None` annotations to edge values (zero, negative, empty, whitespace, `None`, large bounds).
  **类型感知边界矩阵**：为常见类型生成零值、负值、空串、空白、空集合与极大值测试矩阵。
- **Pairwise / Cartesian Capping**: Supports `one_at_a_time` (linear) and `cartesian` (bounded) matrix modes to keep generated test suites concise and readable.
  **组合策略控制**：支持单因子变动与有界笛卡尔积两种组合策略。
- **Ready-to-Edit Stub Emitter**: Generates syntactically valid Python pytest code including optional negative `pytest.raises` skeletons.
  **可执行骨架输出**：直接生成语法合法的 pytest 文件代码片段。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `generate_parametrize` | Generate `@pytest.mark.parametrize` test code for functions in a Python source. |
| `extract_signatures` | Extract parameter names, types, defaults, and return types via AST. |
| `build_edge_values` | Return edge-case test values for a given Python type annotation string. |
| `generate_test_module` | Emit a complete pytest file skeleton covering all public functions in source. |
| `estimate_case_count` | Estimate total parametrized test cases under linear vs cartesian modes. |

## CLI Usage / 命令行用法

```bash
python -m src.py_test_param_gen --list-tools
python -m src.py_test_param_gen --tool generate_parametrize --args '{"source": "def calc(n: int, label: str = \"\") -> int:\n    return n\n"}'
```

## Python API Example / Python 调用示例

```python
from src.py_test_param_gen import handle_tool

out = handle_tool("generate_parametrize", {"source": "def clamp(value: int, limit: int) -> int:\n    return min(value, limit)\n"})
print(out["ok"], out["result"]["functions"][0]["case_count"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
