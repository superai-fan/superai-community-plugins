# Pytest Suite Gap Scanner / Pytest 测试质量与缺口扫描器

Pure-Python 3.12 stdlib AST test-suite quality auditor matching public source APIs against pytest test files.
纯 Python 3.12 标准库 AST 测试质量审计插件，静态分析源码公共接口覆盖缺口与 pytest 用例健康度。

- Homepage: <https://superai.fan/plugins/py-pytest-gap-scan>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **API-to-Test Gap Mapping**: Extracts public functions/methods from source code and matches them against test function names and call/attribute references in `test_*.py` sources.
  **接口缺口映射**：比对源码公共函数/方法与测试文件中的命名和调用引用，定位未测接口。
- **Assertion Hygiene Audit**: Flags assertion-free tests, trivial constant assertions (`assert True`), and `pytest.raises` recognition.
  **断言健康检查**：识别无断言测试、恒真平凡断言与异常断言模式。
- **Mock / Skip / Length Smells**: Detects skipped/xfail tests, excessive mocking/patching per test, and overly long test functions.
  **坏味道检测**：统计跳过装饰器、过度 mock/patch 及过长测试函数。
- **Priority Recommendations**: Ranks untested public APIs by branching complexity and parameter count so teams test the riskiest paths first.
  **优先级推荐**：按分支复杂度与参数数量排序推荐优先补测的接口。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `audit_test_file` | Audit one pytest file for assertion hygiene, trivial asserts, skips, mocks, and long tests. |
| `find_api_gaps` | Match public source functions/methods against test files and report untested APIs. |
| `recommend_test_cases` | Rank untested public APIs by complexity and emit suggested pytest stub names. |
| `score_suite_health` | Compute an aggregate 0-100 test-suite health score across source and test maps. |
| `list_test_inventory` | List discovered test functions, parametrized markers, assertion counts, and fixtures. |

## CLI Usage / 命令行用法

```bash
python -m src.py_pytest_gap_scan --list-tools
python -m src.py_pytest_gap_scan --tool audit_test_file --args '{"source": "def test_ok():\n    assert 1 + 1 == 2\n"}'
```

## Python API Example / Python 调用示例

```python
from src.py_pytest_gap_scan import handle_tool

out = handle_tool("find_api_gaps", {"sources": {"app.py": "def calc(x):\n    return x\n"}, "tests": {"test_app.py": "def test_other():\n    assert 1 == 1\n"}})
print(out["ok"], out["result"]["untested_apis"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
