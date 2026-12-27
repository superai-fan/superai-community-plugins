# Python Public API Docstring Coverage Auditor (`docstring-cov-qa`)

Python 公共接口文档字符串覆盖审计器 — Pure Python stdlib MCP plugin using `ast.parse` only to measure module/class/function docstring coverage, verify Google-style `Args:` / `Returns:` parity against function signatures, and generate starter docstring skeletons.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `audit_docstring_coverage` | Calculate docstring coverage across modules, classes, functions, and methods. | 统计模块、类、函数与方法的文档字符串覆盖率与缺失项。 |
| `check_docstring_parity` | Check Google-style `Args:` / `Returns:` sections against actual parameter names and return types. | 校验文档中的 `Args:`/`Returns:` 与函数真实参数及返回值是否一致。 |
| `suggest_docstring_stubs` | Generate ready-to-paste Google-style docstring skeletons for undocumented symbols. | 为缺失文档的公共符号生成标准 Google 风格 docstring 模板。 |
| `render_docstring_report` | Combine coverage and parity audits into a Markdown review report with pass/fail threshold. | 综合覆盖率与一致性审计输出带阈值判定的 Markdown 报告。 |

## CLI Usage / 命令行用法

```bash
python -m src.docstring_cov_qa --list-tools
python -m src.docstring_cov_qa --tool audit_docstring_coverage --args '{"source":"\"\"\"Mod.\"\"\"\ndef f(a):\n    return a\n"}'
```

## Testing / 运行测试

```bash
python -m pytest -q
```

## Zero-Trust Notes / 零信任说明

- Pure Python 3.12 standard library only (`argparse`, `ast`, `json`, `re`, `typing`).
- Strictly parses text via `ast.parse`; zero code execution, filesystem, or network access.
