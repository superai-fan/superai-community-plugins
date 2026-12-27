# Python AST Dead-Symbol & Unused-Import Auditor (`dead-code-finder`)

Python 死代码与冗余导入静态审计器 — Pure Python stdlib MCP plugin using `ast.parse` only to detect unused imports (honoring `__all__`), unreachable statements after terminal nodes, shadowed local variables, and dead private helper functions/classes.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `find_unused_imports` | Identify `import` and `from ... import` bindings never referenced in module code or `__all__`. | 检测模块中从未被引用且未在 `__all__` 导出的冗余导入。 |
| `find_unreachable_code` | Detect statements appearing after `return`, `raise`, `break`, or `continue` in any block. | 检测 `return`/`raise`/`break`/`continue` 之后的不可达语句。 |
| `find_dead_private_symbols` | Flag `_private` helper functions and classes that have zero references in the module. | 标记模块内没有任何引用的私有函数与私有类。 |
| `audit_dead_code` | Combined static audit also reporting local variables shadowing builtins or outer names. | 综合静态审计，同时报告遮蔽内置名或外层作用域的局部变量。 |

## CLI Usage / 命令行用法

```bash
python -m src.dead_code_finder --list-tools
python -m src.dead_code_finder --tool audit_dead_code --args '{"source":"import os\ndef f():\n    return 1\n    x = 2\n"}'
```

## Testing / 运行测试

```bash
python -m pytest -q
```

## Zero-Trust Notes / 零信任说明

- Pure Python 3.12 standard library only (`argparse`, `ast`, `json`, `typing`).
- Strictly parses text via `ast.parse`; zero code execution, filesystem, or network access.
