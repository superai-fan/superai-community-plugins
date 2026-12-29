# py-exception-qa — Python Exception Hierarchy & Catch AST QA / Python 异常处理层级与吞异常 AST 审计器

Pure Python 3.12 stdlib MCP plugin that statically inspects Python exception hierarchies and `try`/`except` blocks using `ast.parse` (zero execution) to catch bare/broad catches, swallowed errors, missing `raise ... from err` chaining, unused exception variables, and non-standard exception names.

纯 Python 3.12 标准库实现的 MCP 插件，通过 `ast.parse` 静态审计 Python 自定义异常层级与异常处理块，识别裸捕获、宽泛捕获、吞异常、丢失异常链与命名不规范问题。

## Tools / 工具列表

| Tool | Description | 说明 |
|---|---|---|
| `audit_exception_handlers` | Detect bare/broad excepts, silent handlers, missing `raise ... from`, and unused handler vars | 检测裸 except、宽泛捕获、静默吞异常、缺失 `from` 链与未使用变量 |
| `inspect_exception_hierarchy` | Map custom exception subclasses and check `*Error` naming & `BaseException` inheritance | 梳理自定义异常继承树并检查命名规范与基类选择 |
| `score_error_hygiene` | Compute a 0–100 error-handling hygiene score and A–F grade | 按缺陷密度计算异常处理规范得分与 A–F 等级 |
| `render_exception_report` | Render a Markdown report combining hierarchy map, handler findings, and score | 生成包含异常层级、问题明细与评级的 Markdown 报告 |

## CLI Usage / 命令行用法

```bash
python -m src.py_exception_qa --list-tools
python -m src.py_exception_qa --tool audit_exception_handlers --args '{"source":"try:\n    int(\"x\")\nexcept:\n    return 0\n"}'
```
