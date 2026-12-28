# Python Docstring Consistency Auditor / Python 文档字符串一致性审计器

Pure-Python 3.12 stdlib AST auditor checking Google, NumPy, and reST docstring accuracy against real Python signatures.
纯 Python 3.12 标准库 AST 文档字符串一致性审计插件，核验 Google / NumPy / reST 风格文档与函数签名的一致性。

- Homepage: <https://superai.fan/plugins/py-docstr-auditor>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Multi-Style Docstring Parser**: Detects and parses Google (`Args:`/`Returns:`/`Raises:`), NumPy (`Parameters\n----------`), and reST (`:param x:`/`:returns:`/`:raises X:`) docstrings.
  **多风格解析**：支持 Google、NumPy 与 reST 三种主流文档字符串风格。
- **Signature Drift Audit**: Flags missing parameter descriptions, stale documented args removed from signatures, undocumented `raise` exceptions, and missing `Returns` sections.
  **签名漂移检查**：识别漏写参数、陈旧参数、未记录异常与缺失返回值说明。
- **Coverage & Grading**: Computes docstring coverage percentages for module, classes, and public functions/methods with an A–F grade.
  **覆盖率与评分**：统计模块/类/公共接口文档覆盖率并输出等级。
- **Skeleton Generator**: Generates ready-to-paste Google-style docstring templates for undocumented functions.
  **模板生成**：按真实函数签名生成 Google 风格文档骨架。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `audit_docstrings` | Audit docstring presence, style, and signature consistency for a Python source. |
| `check_signature_drift` | Report only missing, stale, or mismatched parameter/return/raise docs. |
| `detect_style` | Detect whether a docstring uses Google, NumPy, reST, or summary-only style. |
| `generate_docstring` | Generate a Google-style docstring skeleton from a Python function signature. |
| `audit_files` | Batch-audit multiple Python sources with aggregate coverage stats. |

## CLI Usage / 命令行用法

```bash
python -m src.py_docstr_auditor --list-tools
python -m src.py_docstr_auditor --tool audit_docstrings --args '{"source": "def f(x):\n    \"\"\"Do work.\"\"\"\n    return x\n"}'
```

## Python API Example / Python 调用示例

```python
from src.py_docstr_auditor import handle_tool

out = handle_tool("audit_docstrings", {"source": "def add(a, b):\n    \"\"\"Add.\n\n    Args:\n        a: first\n    \"\"\"\n    return a + b\n"})
print(out["ok"], out["result"]["findings"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
