# Python Logging Hygiene Auditor / Python 日志规范与敏感字段审计器

Pure-Python 3.12 stdlib AST auditor for logging performance, exception context, sensitive-field exposure, and `print()` leftovers.
纯 Python 3.12 标准库 AST 日志规范审计插件，检查急切格式化、异常堆栈丢失、敏感字段泄露与调试打印残留。

- Homepage: <https://superai.fan/plugins/py-logging-audit>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Lazy Formatting Check (`LG001`)**: Flags eager f-strings, `.format()`, `%`, and string concatenation inside `logger.*` calls where `%s` lazy args avoid wasted formatting.
  **懒加载格式化检查**：识别日志调用中的 f-string / `.format` / 字符串拼接。
- **Exception Context (`LG002`)**: Detects `logger.error(...)` inside `except` blocks missing `exc_info=True` (suggesting `logger.exception(...)`).
  **异常上下文检查**：提示异常处理器内使用 `logger.exception` 或 `exc_info=True`。
- **Sensitive Field Exposure (`LG003`)**: Flags credential-like variable names passed directly into log statements or `extra={...}` dicts.
  **敏感字段泄露检测**：识别被直接写入日志的凭据类变量与字段名。
- **Leftover `print()` & Level Hygiene (`LG004`–`LG006`)**: Detects non-CLI `print()` calls, root `logging.*` calls bypassing `getLogger(__name__)`, and deprecated `warn()` calls.
  **残留打印与级别规范**：识别残留 `print()`、直接调用根 logger 及废弃的 `warn()`。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `audit_logging` | Run all logging hygiene rules (`LG001`–`LG006`) on one Python source. |
| `audit_files` | Batch-audit logging practices across multiple Python files. |
| `find_sensitive_logs` | Return only `LG003` potential sensitive-field exposure findings. |
| `find_eager_formatting` | Return only `LG001` eager string-formatting findings in logger calls. |
| `explain_rule` | Explain a rule code (`LG001`–`LG006`) or list all rules. |

## CLI Usage / 命令行用法

```bash
python -m src.py_logging_audit --list-tools
python -m src.py_logging_audit --tool audit_logging --args '{"source": "logger.info(f\"user={uid}\")\n"}'
```

## Python API Example / Python 调用示例

```python
from src.py_logging_audit import handle_tool

out = handle_tool("audit_logging", {"source": "logger.warn('deprecated call')\n"})
print(out["ok"], out["result"]["findings"][0]["code"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
