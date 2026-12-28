# Python Branch & MC/DC QA (`py-cov-branch-qa`)

Pure-Python AST conditional-branch and MC/DC-lite test-obligation enumerator, zero network calls, zero third-party dependencies.

纯 Python AST 条件分支与 MC/DC 轻量测试义务枚举器，零网络调用，零第三方依赖。

## Features / 功能特性

- **Decision Point Enumeration**: Extracts every `if`, `elif`, `while`, conditional expression (`a if cond else b`), and `assert` boolean decision.
- **MC/DC-Lite Test Pair Generator**: Builds minimal independent-effect condition toggle checklists for `and`/`or` expressions.
- **Dead & Constant Branch Detection**: Flags `if True:`, `if False:`, tautologies (`x and False`), and duplicate literal checks.
- **Branch Obligation Scoring**: Computes total decision count, MC/DC vector count, and high-complexity test hotspots per function.
- **Markdown Checklist Export**: Emits a ready-to-check test plan table for code reviews and QA sign-off.

## Tools / 工具列表

| Tool | Description / 说明 |
|------|--------------------|
| `enumerate_branches` | Extract all branch decision points, atomic conditions, and outcomes from Python source. |
| `generate_mcdc_vectors` | Build MC/DC-lite truth-table test vectors for compound boolean decisions. |
| `detect_dead_branches` | Flag constant-truth, constant-false, and contradictory conditional branches. |
| `summarize_test_obligations` | Summarize per-function decision count, MC/DC vector count, and priority tier. |
| `export_branch_checklist` | Render a Markdown test checklist covering every discovered decision obligation. |

## CLI Usage / 命令行用法

```bash
python -m src.py_cov_branch_qa --list-tools
python -m src.py_cov_branch_qa --tool generate_mcdc_vectors --args '{"source": "def allow(is_admin, is_active):\n    if is_admin and is_active:\n        return True\n    return False\n"}'
```

## Python API Example / Python API 示例

```python
from src import PLUGIN_ID, handle_tool

code = """
def approve(is_valid, has_quota, is_admin):
    if (is_valid and has_quota) or is_admin:
        return True
    return False
"""

res = handle_tool("generate_mcdc_vectors", {"source": code})
assert res["ok"] is True
print(PLUGIN_ID, res["result"]["total_vectors"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
