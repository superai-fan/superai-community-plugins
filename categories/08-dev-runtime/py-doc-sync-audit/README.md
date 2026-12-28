# Python Doc-to-Code Sync Auditor / Python 文档示例代码同步审计器

Pure-Python 3.12 stdlib validator that extracts fenced `python` blocks from Markdown documentation, checks AST syntax, and verifies call signatures against real Python source code.
纯 Python 3.12 标准库文档示例代码校验插件，提取 Markdown 中的 `python` 代码块并与真实源码签名比对。

- Homepage: <https://superai.fan/plugins/py-doc-sync-audit>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Markdown Fence Extraction**: Parses triple-backtick `python`/`py` fenced snippets with exact starting line numbers and optional `...` truncation tolerance.
  **代码块提取**：精确提取 `python`/`py` 围栏代码块与原始行号。
- **AST Syntax Check**: Verifies every snippet parses cleanly under Python 3.12 `ast.parse` without executing untrusted example code.
  **语法静态校验**：纯 AST 零执行校验每个示例是否语法合法。
- **Signature Drift Detection**: Extracts calls and keyword arguments inside doc examples and flags unknown functions, stale keyword names, and too many positional arguments against the provided module source.
  **签名漂移检测**：核对文档示例中的函数名、关键字参数与位置参数个数是否匹配源码。
- **Undocumented API Report**: Lists public module functions never showcased in any doc snippet and computes a sync score.
  **未覆盖接口统计**：汇总尚未在文档示例中出现的公共函数并评分。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `audit_doc_sync` | Extract Markdown python blocks and verify syntax plus call signatures against module source. |
| `extract_python_blocks` | Extract fenced `python`/`py` code blocks with line numbers from Markdown. |
| `check_snippets_syntax` | Verify AST parseability of all python code blocks in a Markdown document. |
| `extract_module_api` | Extract public function signatures (args, kwonly, varargs, kwargs) from Python source. |
| `find_undocumented_apis` | List public module functions not referenced in any Markdown code example. |

## CLI Usage / 命令行用法

```bash
python -m src.py_doc_sync_audit --list-tools
python -m src.py_doc_sync_audit --tool check_snippets_syntax --args '{"markdown": "```python\nx = 1 + 2\n```\n"}'
```

## Python API Example / Python 调用示例

```python
from src.py_doc_sync_audit import handle_tool

out = handle_tool("audit_doc_sync", {"markdown": "```python\nadd(1, 2)\n```", "source": "def add(left, right):\n    return left + right\n"})
print(out["ok"], out["result"]["score"], out["result"]["grade"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
