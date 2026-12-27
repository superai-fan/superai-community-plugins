# Diff Symbol & Test Impact Mapper (`diff-impact-mapper`)

变更符号与受影响测试映射器 — Pure Python stdlib MCP plugin combining unified diff hunk parsing with Python `ast.parse` import/symbol analysis to identify impacted symbols, reverse-dependent modules, and minimal affected pytest targets.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `map_diff_symbols` | Map changed hunk line ranges from a unified diff onto enclosing Python functions and classes. | 将统一 diff 的 hunk 变更行映射到所属的 Python 函数与类符号。 |
| `build_import_graph` | Parse Python module sources via AST to construct forward and reverse dependency maps. | 通过 AST 解析 Python 源码构建正向与反向模块导入依赖图。 |
| `select_impacted_tests` | Traverse reverse imports from modified files and output minimal affected pytest targets. | 从变更文件沿反向依赖图传播，筛选受影响的最小 pytest 测试列表。 |
| `generate_impact_summary` | Produce a combined Markdown impact summary covering changed symbols, blast radius, and pytest command. | 生成涵盖变更符号、影响半径与建议测试命令的 Markdown 总结。 |

## CLI Usage / 命令行用法

```bash
python -m src.diff_impact_mapper --list-tools
python -m src.diff_impact_mapper --tool build_import_graph --args '{"modules":{"src/a.py":"import os\n","src/b.py":"from src import a\n"}}'
```

## Testing / 运行测试

```bash
python -m pytest -q
```

## Zero-Trust Notes / 零信任说明

- Pure Python 3.12 standard library only (`argparse`, `ast`, `collections`, `json`, `re`, `typing`).
- Strictly parses text via `ast.parse`; zero code execution, filesystem, or network access.
