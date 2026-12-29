# Python Asyncio Blocking & Anti-Pattern Lens (`py-async-antipat`)

Python 异步阻塞与反模式静态审计器 — Pure Python stdlib MCP plugin using `ast.parse` only to detect blocking calls inside `async def` functions, unawaited local coroutine calls, bare `create_task` fire-and-forget calls, and synchronous `open()`/`input()` event-loop stalls.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `audit_async_antipatterns` | Run all blocking-call, unawaited-coroutine, and task-ref checks across Python source. | 对 Python 源码执行阻塞调用、未 await 协程与任务引用等综合检查。 |
| `detect_blocking_calls` | List synchronous calls (`time.sleep`, `open`, `input`, etc.) inside `async def` bodies. | 检测 `async def` 函数体内的同步阻塞调用位置与建议替代方案。 |
| `find_unawaited_coroutines` | Identify calls to module-local `async def` functions made without `await` or task wrapping. | 识别调用同模块 `async def` 函数时遗漏 `await` 的位置。 |
| `render_async_report` | Render a Markdown asyncio audit summary with pass/fail status and remediation tips. | 生成含通过状态与修复建议的 Markdown 异步审计报告。 |

## CLI Usage / 命令行用法

```bash
python -m src.py_async_antipat --list-tools
python -m src.py_async_antipat --tool audit_async_antipatterns --args '{"source":"import time\nasync def run():\n    time.sleep(1)\n"}'
```

## Testing / 运行测试

```bash
python -m pytest -q
```

## Zero-Trust Notes / 零信任说明

- Pure Python 3.12 standard library only (`argparse`, `ast`, `json`, `typing`).
- Strictly parses text via `ast.parse`; zero code execution, filesystem, or network access.
