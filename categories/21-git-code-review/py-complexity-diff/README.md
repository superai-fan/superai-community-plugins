# py-complexity-diff — PR Complexity-Delta & Debt Regression QA / PR 复杂度增量与技术债回归门禁

Pure Python 3.12 stdlib MCP plugin that compares before/after Python module ASTs to catch cyclomatic complexity, nesting depth, parameter count, and function-length regressions.

纯 Python 3.12 标准库实现的 MCP 插件，对比变更前后的 Python 模块 AST，识别圈复杂度、嵌套深度、参数数量及函数行数退化并执行 PR 门禁校验。

## Tools / 工具列表

| Tool | Description | 说明 |
|---|---|---|
| `measure_module_functions` | Measure cyclomatic complexity, max nesting depth, parameter count, and lines per function | 统计模块各函数的圈复杂度、最大嵌套深度、参数数与行数 |
| `diff_complexity` | Compare baseline vs candidate source and list regressions, improvements, and new functions | 对比基线与候选源码，输出退化、改善与新增函数 |
| `check_complexity_gate` | Evaluate complexity deltas and new-function caps against PR gate thresholds | 按门禁阈值校验复杂度增量与新函数上限 |
| `render_complexity_report` | Render a Markdown PR complexity delta report with gate verdict | 生成包含门禁结论与函数级增量表的 Markdown 报告 |

## CLI Usage / 命令行用法

```bash
python -m src.py_complexity_diff --list-tools
python -m src.py_complexity_diff --tool measure_module_functions --args '{"source":"def f(a):\n    return a if a > 0 else 0\n"}'
```
