# Python ABC & Override Auditor (`py-abc-protocol`)

Pure-Python AST `ABC`, `@abstractmethod`, and `@override` contract checker, zero network calls, zero third-party dependencies.

纯 Python AST `ABC`、`@abstractmethod` 与 `@override` 契约检查器，零网络调用，零第三方依赖。

## Features / 功能特性

- **AB001 Missing Abstract Method Implementation**: Flags concrete subclasses failing to implement inherited `@abstractmethod` members.
- **AB002 Orphan `@abstractmethod` Outside `ABC`**: Flags `@abstractmethod` defined on a class that does not inherit from `ABC` or use `ABCMeta`.
- **AB003 Liskov Required-Parameter Violation**: Detects overriding methods that add new required parameters not present in the base method.
- **AB004 Liskov Async / Sync Mismatch**: Flags overriding a sync method with `async def` or vice versa.
- **AB005 Invalid `@override` Decorator**: Flags `@override` methods that match no method in any resolved base class.
- **AB006 Missing Base Parameter Drop**: Flags overrides dropping base positional/keyword parameter names without `**kwargs`.

## Tools / 工具列表

| Tool | Description / 说明 |
|------|--------------------|
| `audit_abc_hierarchy` | Run AB001–AB006 checks across class hierarchies in Python source. |
| `extract_class_hierarchy` | Extract base classes, abstract methods, overrides, and concrete methods per class. |
| `check_subclass_completeness` | Focus on concrete subclasses missing inherited `@abstractmethod` implementations. |
| `check_liskov_overrides` | Compare overriding method signatures against base definitions for LSP safety. |
| `audit_abc_batch` | Audit multiple `{path, source}` Python files and rank hierarchy compliance scores. |

## CLI Usage / 命令行用法

```bash
python -m src.py_abc_protocol --list-tools
python -m src.py_abc_protocol --tool audit_abc_hierarchy --args '{"source": "from abc import ABC, abstractmethod\nclass Store(ABC):\n    @abstractmethod\n    def load(self, key): ...\nclass MemStore(Store):\n    pass\n"}'
```

## Python API Example / Python API 示例

```python
from src import PLUGIN_ID, handle_tool

code = """
from abc import ABC, abstractmethod

class Handler(ABC):
    @abstractmethod
    def run(self, item): ...

class BadHandler(Handler):
    def run(self, item, extra_req):
        return item
"""

res = handle_tool("audit_abc_hierarchy", {"source": code})
assert res["ok"] is True
print(PLUGIN_ID, res["result"]["score"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
