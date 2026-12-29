# Python AST Complexity & Smell Reviewer (`py-complexity-lens`)

Python 复杂度与坏味道静态评审器 — Pure Python stdlib MCP plugin using `ast.parse` only to compute McCabe cyclomatic complexity, cognitive complexity, Halstead maintainability index, and common structural code smells.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `analyze_python_complexity` | Compute per-function McCabe cyclomatic complexity, cognitive complexity, nesting depth, parameter count, and letter grade. | 计算函数级圈复杂度、认知复杂度、嵌套深度、参数数量与风险评级。 |
| `compute_maintainability_index` | Calculate Halstead volume/difficulty/effort and normalized SEI Maintainability Index (0–100). | 计算 Halstead 体积/难度/工作量与归一化可维护性指数（0–100）。 |
| `detect_code_smells` | Detect deep nesting, long functions, too many params, mutable defaults, silent handlers, duplicate branches, and excessive returns. | 检测深嵌套、长函数、多参数、可变默认参数、空异常处理、重复分支与过多返回。 |
| `generate_review_report` | Combine metrics and smells into a prioritized Markdown review report with verdict (`approve` / `comment` / `request_changes`). | 综合指标与坏味道生成分级 Markdown 评审报告与审查结论。 |

## CLI Usage / 命令行用法

```bash
python -m src.py_complexity_lens --list-tools
python -m src.py_complexity_lens --tool analyze_python_complexity --args '{"source":"def f(x):\n    if x > 0:\n        return x\n    return -x\n"}'
python -m src.py_complexity_lens --tool generate_review_report --args '{"source":"def g(a, b, c, d, e, f, g):\n    return a\n","filename":"sample.py"}'
```

## Testing / 运行测试

```bash
python -m pytest -q
```

## Zero-Trust Notes / 零信任说明

- Pure Python 3.12 standard library only (`argparse`, `ast`, `json`, `math`, `typing`).
- Strictly parses text with `ast.parse` without executing analyzed code. Zero network or filesystem access.
