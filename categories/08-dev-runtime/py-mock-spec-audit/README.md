# Python Mock Spec Auditor (`py-mock-spec-audit`)

Pure-Python AST auditor for unit-test mock hygiene, zero network calls, zero third-party dependencies.

纯 Python AST 单元测试 Mock 卫生审计器，零网络调用，零第三方依赖。

## Features / 功能特性

- **MS001 Missing `spec`/`spec_set`/`autospec`**: Flags bare `Mock()` / `MagicMock()` / `AsyncMock()` instantiations that silently accept typoed attributes.
- **MS002 Missing `autospec=True` on `patch`**: Detects `patch()` / `patch.object()` / `patch.multiple()` calls lacking `autospec` or `spec`.
- **MS003 Unasserted Mock**: Finds local mock variables or patch targets created in a test function with zero assertion calls or `assert` references.
- **MS004 Excessive Mocking Density**: Warns when a single test function creates too many mocks (default threshold: 4).
- **MS005 Fragile Patch Path**: Flags overly deep dotted targets, private `_attr` targets, or stdlib internal module patches.
- **MS006 Over-Permissive `patch.object` / `side_effect`**: Flags `return_value=Mock()` chains and lambda `side_effect` returning bare mocks.
- **MS007 Missing `create=True` Risk Check**: Flags `patch(..., create=True)` which can mask deleted attributes or renamed symbols.
- **Patch Inventory & Refactor Suggestions**: Produces a structured inventory and ready-to-apply hardened snippets.

## Tools / 工具列表

| Tool | Description / 说明 |
|------|--------------------|
| `audit_mock_hygiene` | Run all MS001–MS007 AST checks on a single Python test source and return findings + score. |
| `audit_mock_batch` | Audit multiple `{path, source}` test files and rank riskiest test suites. |
| `extract_patch_inventory` | List every `patch(...)`, `Mock(...)`, `MagicMock(...)`, and `monkeypatch.setattr(...)` usage with target metadata. |
| `score_mock_density` | Compute per-test mock count, assertion ratio, and over-mocking severity metrics. |
| `suggest_mock_fixes` | Generate actionable `autospec=True` / `spec_set=` refactor hints for detected findings. |

## CLI Usage / 命令行用法

```bash
python -m src.py_mock_spec_audit --list-tools
python -m src.py_mock_spec_audit --tool audit_mock_hygiene --args '{"source": "from unittest.mock import MagicMock\ndef test_flow():\n    svc = MagicMock()\n    svc.run()\n"}'
```

## Python API Example / Python API 示例

```python
from src import PLUGIN_ID, handle_tool

sample = """
from unittest.mock import patch, MagicMock

@patch("app.service.Client")
def test_fetch(mock_client):
    helper = MagicMock()
    helper.call()
"""

res = handle_tool("audit_mock_hygiene", {"source": sample})
assert res["ok"] is True
print(PLUGIN_ID, res["result"]["score"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
