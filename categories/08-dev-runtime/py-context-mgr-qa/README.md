# Python Context Manager & Resource Auditor / Python 上下文管理器与资源审计器

Pure-Python 3.12 stdlib AST auditor for resource lifetimes, `with` blocks, lock/temp handle safety, and context-manager protocol completeness.
纯 Python 3.12 标准库 AST 资源生命周期、`with` 语句与上下文管理器协议完整性审计插件。

- Homepage: <https://superai.fan/plugins/py-context-mgr-qa>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Leaky Resource Detection (`CM001`–`CM002`)**: Flags `open()`, `NamedTemporaryFile()`, `TemporaryDirectory()`, and lock `acquire()` calls outside `with` or `try`/`finally` blocks.
  **资源泄漏检测**：识别脱离 `with`/`try-finally` 的文件打开、临时资源创建与手动加锁。
- **Context-Manager Protocol Check (`CM003`–`CM004`)**: Finds classes defining only one of `__enter__`/`__exit__` (or `__aenter__`/`__aexit__`) and flags `__exit__` returning `True` unconditionally.
  **协议配对检查**：检查上下文管理器方法配对与盲目吞错的 `__exit__`。
- **Broad `with` Block Check (`CM005`)**: Flags overly long `with` bodies holding locks or file handles longer than necessary.
  **过宽 with 块检查**：提示缩短持有锁或文件句柄的作用域。
- **Redundant Nested `with` (`CM006`)**: Suggests combining nested `with` statements using Python's multi-context syntax.
  **嵌套合并建议**：提示合并多余嵌套的 `with` 语句。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `audit_resources` | Run all context-manager and resource-safety checks (`CM001`–`CM006`) on one Python source. |
| `audit_files` | Batch-audit multiple Python source files with aggregate grades. |
| `find_unmanaged_resources` | Return only `CM001`–`CM002` unmanaged handle/lock findings. |
| `check_protocol_pairs` | Verify `__enter__`/`__exit__` and `__aenter__`/`__aexit__` method completeness. |
| `explain_rule` | Explain a rule code (`CM001`–`CM006`) or list all rules. |

## CLI Usage / 命令行用法

```bash
python -m src.py_context_mgr_qa --list-tools
python -m src.py_context_mgr_qa --tool audit_resources --args '{"source": "fh = open(\"data.txt\")\n"}'
```

## Python API Example / Python 调用示例

```python
from src.py_context_mgr_qa import handle_tool

out = handle_tool("audit_resources", {"source": "with open('data.txt') as fh:\n    data = fh.read()\n"})
print(out["ok"], out["result"]["score"], out["result"]["grade"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
