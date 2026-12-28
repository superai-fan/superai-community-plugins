# Python Module State & Globals Auditor / Python 全局状态与副作用审计器

Pure-Python 3.12 stdlib AST auditor for module-level mutable state, mutable default arguments, `global`/`nonlocal` mutations, and import-time side effects.
纯 Python 3.12 标准库 AST 模块全局状态、可变默认参数与导入期副作用审计插件。

- Homepage: <https://superai.fan/plugins/py-globals-audit>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Mutable Default Arguments (`GL001`)**: Flags list, dict, set, and call defaults in function/method signatures.
  **可变默认参数**：检测函数签名中的列表/字典/集合或动态调用默认值。
- **Mutable Module Globals (`GL002`)**: Identifies top-level mutable containers (`[]`, `{}`, `set()`, `list()`, `dict()`) that risk cross-request or cross-thread state leakage.
  **模块级可变状态**：识别易导致并发串态的顶层可变容器。
- **`global` / `nonlocal` Mutations (`GL003`–`GL004`)**: Flags functions mutating enclosing or module state.
  **作用域写入审计**：检测 `global` 与 `nonlocal` 声明及隐蔽写入。
- **Import-Time Side Effects (`GL005`–`GL006`)**: Detects top-level I/O, printing, logging setup, or arbitrary calls executed on import, plus late-binding closure variables inside loops.
  **导入副作用与闭包陷阱**：检测模块顶层副作用调用与循环内闭包晚绑定问题。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `audit_module_state` | Run all state and side-effect checks (`GL001`–`GL006`) on a Python source. |
| `find_mutable_defaults` | Find only mutable default argument expressions in function definitions. |
| `find_import_side_effects` | Find top-level executable side-effect calls run at import time. |
| `audit_files` | Batch-audit multiple Python files with aggregate thread-safety scores. |
| `explain_rule` | Explain a rule code (`GL001`–`GL006`) or list all rules. |

## CLI Usage / 命令行用法

```bash
python -m src.py_globals_audit --list-tools
python -m src.py_globals_audit --tool find_mutable_defaults --args '{"source": "def f(items=[]):\n    return items\n"}'
```

## Python API Example / Python 调用示例

```python
from src.py_globals_audit import handle_tool

out = handle_tool("audit_module_state", {"source": "CACHE = {}\ndef add(k, v, buf=[]):\n    global CACHE\n    CACHE[k] = v\n"})
print(out["ok"], out["result"]["finding_count"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
