# Python Exception Handling Auditor / Python 异常处理与链式规范审计器

Pure-Python 3.12 stdlib AST auditor for exception-handling hygiene, chaining, ordering, and `try`-block granularity.
纯 Python 3.12 标准库 AST 异常处理规范审计插件，检查异常链、捕获范围、静默吞错与子类遮蔽顺序。

- Homepage: <https://superai.fan/plugins/py-exception-audit>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Bare & Broad Handlers (`EX001`–`EX002`)**: Flags bare `except:` and overly broad `BaseException` / `Exception` catches without re-raising.
  **裸捕获与宽泛捕获**：识别裸 `except:` 及未重新抛出的宽泛异常处理器。
- **Silent Swallows (`EX003`)**: Detects `pass`, `...`, `continue`, or `return None` handlers that drop errors silently.
  **静默吞错检测**：定位仅含 `pass`/`continue`/`...` 的异常吞没块。
- **Chaining & Ordering (`EX004`–`EX005`)**: Flags re-thrown new exceptions missing `from exc` chaining and unreachable subclass handlers shadowed by a parent class above them.
  **异常链与顺序检查**：检测缺失 `raise ... from exc` 链式上下文及被父类遮蔽的不可达子类分支。
- **Wide `try` Blocks (`EX006`)**: Measures statement count inside `try` bodies and flags overly broad blocks obscuring the fault site.
  **过宽 try 块检测**：统计 `try` 主体语句数，建议缩小受保护范围。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `audit_exceptions` | Run full exception-handling audit (`EX001`–`EX006`) on one Python source. |
| `audit_files` | Batch-audit multiple Python source files with aggregate counts and grades. |
| `check_chaining` | Focus on `raise NewError(...)` statements inside handlers lacking `from exc`. |
| `check_handler_order` | Find unreachable exception subclass handlers shadowed by earlier broad types. |
| `explain_rule` | Explain a rule code (`EX001`–`EX006`) or list all rules. |

## CLI Usage / 命令行用法

```bash
python -m src.py_exception_audit --list-tools
python -m src.py_exception_audit --tool audit_exceptions --args '{"source": "try:\n    x = 1\nexcept:\n    raise\n"}'
```

## Python API Example / Python 调用示例

```python
from src.py_exception_audit import handle_tool

out = handle_tool("audit_exceptions", {"source": "try:\n    x = int('a')\nexcept ValueError:\n    raise RuntimeError('bad')\n"})
print(out["ok"], out["result"]["finding_count"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
