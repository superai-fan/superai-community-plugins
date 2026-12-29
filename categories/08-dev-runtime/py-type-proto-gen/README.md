# Python Protocol Stub Extractor (`py-type-proto-gen`)

Pure-Python AST duck-typing and `typing.Protocol` interface extractor, zero network calls, zero third-party dependencies.

纯 Python AST 鸭子类型与 `typing.Protocol` 接口提取器，零网络调用，零第三方依赖。

## Features / 功能特性

- **Parameter Surface Inference**: Tracks attribute reads, method calls with arg counts, subscript accesses, iteration, and `len()` usage on function parameters.
- **Cross-Function/Module Aggregation**: Merges observed requirements for the same parameter name across multiple modules into one structural contract.
- **Ready-to-Use `Protocol` Stub Generation**: Emits clean Python `class <Name>(Protocol):` definitions with inferred method signatures and typed properties.
- **Structural Compatibility Checker**: Validates whether a concrete Python class definition satisfies a generated or declared contract dict.
- **Contract Complexity Summary**: Reports required attribute/method counts to guide dependency inversion.

## Tools / 工具列表

| Tool | Description / 说明 |
|------|--------------------|
| `infer_parameter_contracts` | Infer attributes, methods, and container traits accessed on function parameters. |
| `generate_protocol_stub` | Emit a `typing.Protocol` Python stub class for a target parameter across source code. |
| `extract_protocols_batch` | Aggregate duck-typed parameter usage across multiple `{path, source}` modules. |
| `check_class_conformance` | Check whether a concrete class in Python source implements required attrs and methods. |
| `summarize_duck_surface` | Summarize all untyped duck-typed parameters and rank richest interfaces. |

## CLI Usage / 命令行用法

```bash
python -m src.py_type_proto_gen --list-tools
python -m src.py_type_proto_gen --tool generate_protocol_stub --args '{"source": "def run(store):\n    raw = store.get(\"key\")\n    store.save(raw)\n    return store.name\n", "param_name": "store", "protocol_name": "StoreLike"}'
```

## Python API Example / Python API 示例

```python
from src import PLUGIN_ID, handle_tool

code = """
def sync_user(repo, user_id):
    user = repo.fetch(user_id)
    repo.commit(user)
    return repo.region
"""

res = handle_tool("generate_protocol_stub", {"source": code, "param_name": "repo", "protocol_name": "UserRepo"})
assert res["ok"] is True
print(PLUGIN_ID, res["result"]["stub"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
