# Python Async Pitfall Linter / Python Async/Await 陷阱审计器

Pure-Python 3.12 stdlib AST linter for `asyncio` and `async`/`await` concurrency pitfalls.
纯 Python 3.12 标准库 AST 异步协程陷阱静态审计插件。

- Homepage: <https://superai.fan/plugins/py-async-lint-kit>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Blocking Call Detection (`AS001`)**: Flags synchronous blocking calls (`time.sleep`, sync file `open`, blocking `input`, `Path.read_text`, etc.) inside `async def` bodies.
  **阻塞调用检测**：识别协程内可能阻塞事件循环的同步调用。
- **Unawaited Coroutine Hints (`AS002`)**: Cross-references local `async def` definitions and flags direct calls lacking `await` (or `create_task`/`gather`).
  **漏写 await 检测**：识别调用本地 `async def` 函数但未使用 `await` 的可疑位置。
- **Fire-and-Forget Tasks (`AS003`)**: Detects `asyncio.create_task(...)` statements whose task reference is discarded instead of stored or awaited.
  **任务引用丢失检查**：识别未保存句柄的 `create_task` 调用。
- **Timeout & Loop Hygiene (`AS004`–`AS006`)**: Flags `asyncio.gather`/`wait_for` missing timeout guards, deprecated `get_event_loop` patterns, and sequential `await` inside `for` loops.
  **超时与循环优化**：识别缺失超时保护、旧式事件循环接口及循环内串行 `await`。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `audit_async` | Run all `async`/`await` lint checks (`AS001`–`AS006`) on one Python source. |
| `audit_files` | Batch-audit multiple Python source files with cross-file coroutine detection. |
| `find_blocking_calls` | List only blocking synchronous calls executed inside `async def` coroutines. |
| `find_unawaited_calls` | Detect likely unawaited calls to `async def` functions. |
| `explain_rule` | Explain a rule code (`AS001`–`AS006`) or list all rules. |

## CLI Usage / 命令行用法

```bash
python -m src.py_async_lint_kit --list-tools
python -m src.py_async_lint_kit --tool audit_async --args '{"source": "import time\nasync def f():\n    time.sleep(1)\n"}'
```

## Python API Example / Python 调用示例

```python
from src.py_async_lint_kit import handle_tool

out = handle_tool("find_blocking_calls", {"source": "import time\nasync def job():\n    time.sleep(0.5)\n"})
print(out["ok"], out["result"]["count"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
