# Python Doctest AST Auditor (`py-doc-doctest-qa`)

Pure-Python AST docstring `>>>` snippet and syntax auditor with zero dynamic code execution, zero network calls, zero third-party dependencies.

纯 Python AST 文档字符串 `>>>` 示例与语法审计器，零动态代码执行，零网络调用，零第三方依赖。

## Features / 功能特性

- **DT001 Doctest Syntax Error**: Parses every `>>>` / `...` snippet block strictly via `ast.parse` without running it.
- **DT002 Undefined Name Reference**: Checks names referenced inside doctest snippets against module globals, imports, builtins, and prior doctest assignments.
- **DT003 Missing Continuation Prompt**: Flags multiline indented blocks inside doctests missing `...` continuation prefixes.
- **DT004 Missing Expected Output**: Optional check flagging expression snippets without an expected output line beneath them.
- **DT005 Trailing Whitespace / Empty Prompt**: Detects blank `>>>` lines or trailing spaces that cause brittle doctest failures.
- **Coverage Rollup**: Reports how many public functions and classes include valid doctest examples.

## Tools / 工具列表

| Tool | Description / 说明 |
|------|--------------------|
| `audit_doctests` | Run DT001–DT005 static AST checks across all docstrings in Python source. |
| `extract_doctest_blocks` | Extract structured `>>>` / `...` snippet blocks and expected outputs with line numbers. |
| `check_doctest_syntax` | Validate AST syntax of every extracted doctest snippet without running any code. |
| `score_doctest_coverage` | Compute fraction of public functions and classes containing doctest examples. |
| `audit_doctests_batch` | Audit multiple `{path, source}` Python files and rank snippet quality scores. |

## CLI Usage / 命令行用法

```bash
python -m src.py_doc_doctest_qa --list-tools
python -m src.py_doc_doctest_qa --tool audit_doctests --args '{"source": "def add_one(num):\n    \"\"\"Add one.\n\n    >>> add_one(2)\n    3\n    \"\"\"\n    return num + 1\n"}'
```

## Python API Example / Python API 示例

```python
from src import PLUGIN_ID, handle_tool

code = '''
def double(num):
    """Double a number.

    >>> double(4)
    8
    """
    return num * 2
'''

res = handle_tool("audit_doctests", {"source": code})
assert res["ok"] is True
print(PLUGIN_ID, res["result"]["score"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
