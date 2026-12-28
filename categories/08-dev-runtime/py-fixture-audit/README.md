# Pytest Fixture Graph Auditor / Pytest Fixture 依赖与规范审计器

Pure-Python 3.12 stdlib multi-file AST auditor for `pytest` fixtures, scopes, shadowing, and teardown hygiene.
纯 Python 3.12 标准库多文件 AST `pytest` fixture 依赖图、作用域、遮蔽与清理规范审计插件。

- Homepage: <https://superai.fan/plugins/py-fixture-audit>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Cross-File Fixture Graph**: Extracts `@pytest.fixture` definitions (scope, `autouse`, `yield` teardown) and traces fixture-to-fixture and fixture-to-test dependencies.
  **跨文件依赖图**：提取 `@pytest.fixture` 的作用域、`autouse` 与 `yield` 特征并追踪调用链。
- **Unused / Duplicate / Shadowed (`FX001`–`FX003`)**: Flags unused non-autouse fixtures, duplicate names across files, and fixture definitions shadowed by local test helpers.
  **未使用与遮蔽检查**：识别冗余 fixture、重名冲突与作用域遮蔽。
- **Scope Mismatch & Broad-Scope (`FX004`–`FX005`)**: Detects broader-scoped fixtures (`session`/`module`) depending on narrower-scoped fixtures (`function`) and mutable broad-scope returns.
  **作用域冲突检测**：发现高作用域依赖低作用域的非法组合与宽作用域可变返回风险。
- **Missing Teardown Hint (`FX006`)**: Flags fixtures creating temp/db/client/conn resources via `return` without `yield` cleanup.
  **缺失清理提示**：识别创建资源却未通过 `yield` 释放的 fixture。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `audit_fixtures` | Run all fixture checks (`FX001`–`FX006`) across a multi-file test map. |
| `build_fixture_graph` | Return fixture definitions, scopes, dependency edges, and consumer tests. |
| `find_unused_fixtures` | List non-autouse fixtures never referenced by any test or downstream fixture. |
| `check_scope_mismatches` | Detect broad-scope fixtures depending on narrower-scope fixtures. |
| `explain_rule` | Explain a rule code (`FX001`–`FX006`) or list all rules. |

## CLI Usage / 命令行用法

```bash
python -m src.py_fixture_audit --list-tools
python -m src.py_fixture_audit --tool audit_fixtures --args '{"files": {"conftest.py": "import pytest\n@pytest.fixture\ndef sample_item():\n    return 1\n"}}'
```

## Python API Example / Python 调用示例

```python
from src.py_fixture_audit import handle_tool

out = handle_tool("audit_fixtures", {"files": {"test_demo.py": "import pytest\n@pytest.fixture\ndef val():\n    return 1\ndef test_ok(val):\n    assert val == 1\n"}})
print(out["ok"], out["result"]["score"], out["result"]["grade"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
