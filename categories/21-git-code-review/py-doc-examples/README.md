# py-doc-examples — Python Docstring Doctest & Example Linter / Python 文档示例语法与一致性静态审计器

Pure Python 3.12 stdlib MCP plugin that statically extracts `>>>` doctest snippets and fenced Python examples from docstrings, checks syntax with `ast.parse` (zero execution), and verifies symbol consistency against module definitions.

纯 Python 3.12 标准库实现的 MCP 插件，静态提取文档字符串中的 `>>>` doctest 与 fenced Python 代码示例，通过 `ast.parse` 检查语法（不执行任何代码），并校验示例调用的符号是否在模块中真实存在。

## Tools / 工具列表

| Tool | Description | 说明 |
|---|---|---|
| `extract_doc_examples` | Extract all `>>>` doctest blocks and fenced Python code blocks from docstrings | 提取模块/类/函数文档中的 doctest 与代码块示例 |
| `lint_doc_examples` | AST-parse extracted examples for syntax errors and detect unresolved symbol calls | 对示例进行纯 AST 语法检查与未定义符号审计 |
| `check_example_coverage` | Report which public functions/classes include runnable documentation examples | 统计公共函数/类的示例覆盖率与缺失清单 |
| `render_doc_example_report` | Render a Markdown audit summary with syntax errors, missing symbols, and coverage | 生成包含语法错误、符号偏差与覆盖率的 Markdown 报告 |

## CLI Usage / 命令行用法

```bash
python -m src.py_doc_examples --list-tools
python -m src.py_doc_examples --tool lint_doc_examples --args '{"source":"def add(a, b):\n    \"\"\">>> add(1, 2)\n    3\n    \"\"\"\n    return a + b\n"}'
```
