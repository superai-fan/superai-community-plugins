# Python Test Assertion Quality Linter (`py-assert-quality`)

Pure-Python AST test-assertion quality linter, zero network calls, zero third-party dependencies.

纯 Python AST 单元测试断言质量审计器，零网络调用，零第三方依赖。

## Features / 功能特性

- **AQ001 Constant Truthy Assert**: Flags `assert True` / `assert 1` / `assert "ok"` no-op assertions.
- **AQ002 Self-Comparison Tautology**: Detects `assert val == val` or `assert x is x` always-passing checks.
- **AQ003 Float Equality Trap**: Flags `assert score == 0.3` direct float comparisons; recommends `pytest.approx` or `math.isclose`.
- **AQ004 Missing `match=` on `pytest.raises`**: Flags `pytest.raises(ValueError)` without a `match=` message guard.
- **AQ005 Test With Zero Assertions**: Flags `test_*` functions containing neither `assert` statements nor `pytest.raises`/`assert_*` calls.
- **AQ006 `assert len(x) >= 0` / Weak Truthiness**: Flags always-true length checks and bare `assert len(x)` patterns.
- **AQ007 Negated Equality**: Flags `assert not (lhs == rhs)` suggesting `assert lhs != rhs`.

## Tools / 工具列表

| Tool | Description / 说明 |
|------|--------------------|
| `audit_assertions` | Run AQ001–AQ007 checks on a Python test module and return findings + quality score. |
| `audit_assertions_batch` | Audit multiple `{path, source}` test files and rank weakest test suites. |
| `score_test_density` | Compute per-test assertion count, weak-assert ratio, and strength tier. |
| `find_zero_assert_tests` | List all `test_*` functions lacking any assertion or exception expectation. |
| `suggest_assert_fixes` | Emit concrete improved assertion snippets for flagged lines. |

## CLI Usage / 命令行用法

```bash
python -m src.py_assert_quality --list-tools
python -m src.py_assert_quality --tool audit_assertions --args '{"source": "def test_demo():\n    assert 0.3 == 0.1 + 0.2\n"}'
```

## Python API Example / Python API 示例

```python
from src import PLUGIN_ID, handle_tool

code = """
import pytest

def test_value():
    assert True
    with pytest.raises(ValueError):
        int("nope")
"""

res = handle_tool("audit_assertions", {"source": code})
assert res["ok"] is True
print(PLUGIN_ID, res["result"]["score"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
