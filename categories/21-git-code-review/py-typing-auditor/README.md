# Python Type-Annotation Coverage AST Auditor (`py-typing-auditor`)

Python 类型注解覆盖率与严格度审计器 — Pure Python stdlib MCP plugin using `ast.parse` only to measure parameter/return type-annotation coverage, flag `Any` overuse, check `from __future__ import annotations`, and assign strictness grades (A–F).

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `audit_typing_coverage` | Compute parameter, return, and combined type-annotation coverage for a Python module. | 统计 Python 模块的参数、返回值与综合类型注解覆盖率。 |
| `detect_any_usage` | Count explicit `Any` annotations and flag bare generic containers (`dict`, `list`). | 统计显式 `Any` 注解并标记未参数化的裸泛型容器。 |
| `audit_modules_strictness` | Grade multiple Python modules (A–F) and rank worst-covered files for gradual typing. | 对多个模块进行 A–F 严格度评级并输出渐进式补注解优先顺序。 |
| `render_typing_report` | Render a Markdown typing-strictness report with pass/fail threshold check. | 生成带覆盖率阈值判定的 Markdown 类型审计报告。 |

## CLI Usage / 命令行用法

```bash
python -m src.py_typing_auditor --list-tools
python -m src.py_typing_auditor --tool audit_typing_coverage --args '{"source":"def f(a: int) -> int:\n    return a\n"}'
```

## Testing / 运行测试

```bash
python -m pytest -q
```

## Zero-Trust Notes / 零信任说明

- Pure Python 3.12 standard library only (`argparse`, `ast`, `json`, `typing`).
- Strictly parses text via `ast.parse`; zero code execution, filesystem, or network access.
