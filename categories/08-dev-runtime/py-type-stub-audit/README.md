# Python Type & Stub Auditor / Python 类型注解与存根审计器

Pure-Python 3.12 stdlib AST type-annotation coverage auditor, docstring checker, threshold gate, and `.pyi` stub skeleton generator.
纯 Python 3.12 标准库 AST 类型注解覆盖率审计、文档字符串检查、阈值门禁与 `.pyi` 存根生成插件。

- Homepage: <https://superai.fan/plugins/py-type-stub-audit>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Annotation Coverage**: Measures parameter, return, and variable annotation coverage across functions, methods, and module scope (excluding `self`/`cls`).
  **注解覆盖率统计**：按参数、返回值与模块/类变量精准统计类型标注覆盖率。
- **Quality & Docstring Checks**: Flags bare `Any` usage, untyped public APIs, missing docstrings, and legacy `typing.List`/`Dict` style annotations.
  **质量与文档检查**：识别裸 `Any`、未标注公共函数/方法、缺失文档字符串与旧式泛型写法。
- **Threshold Gates**: Evaluates single or multi-file Python sources against configurable coverage gates (`min_param_pct`, `min_return_pct`, `min_docstring_pct`, `max_any_count`).
  **质量门禁校验**：支持单文件与多文件批量门禁判定，输出失败项列表。
- **Stub Skeleton Generator**: Produces clean `.pyi` type-stub skeletons preserving public classes, attributes, functions, and signatures.
  **存根骨架生成**：自动导出符合规范的 `.pyi` 类型存根骨架。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `audit_annotations` | Compute parameter, return, variable, and docstring coverage for a Python source. |
| `find_any_leaks` | Locate bare `Any` annotations and legacy `typing` generic names. |
| `check_quality_gate` | Enforce typing and docstring coverage gates across one or more files. |
| `generate_stub` | Emit a `.pyi` stub skeleton for public classes, functions, and module variables. |
| `audit_files` | Batch-audit multiple Python source files with aggregate metrics and rankings. |

## CLI Usage / 命令行用法

```bash
python -m src.py_type_stub_audit --list-tools
python -m src.py_type_stub_audit --tool audit_annotations --args '{"source": "def f(x: int) -> int:\n    return x\n"}'
```

## Python API Example / Python 调用示例

```python
from src.py_type_stub_audit import handle_tool

out = handle_tool("audit_annotations", {"source": "def add(a: int, b: int) -> int:\n    \"\"\"Add.\"\"\"\n    return a + b\n"})
print(out["ok"], out["result"]["coverage"]["overall_pct"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
