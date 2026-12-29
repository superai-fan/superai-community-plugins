# Changed-Function to Unit-Test Gap Mapper (`test-cov-gap-map`)

变更函数与单测覆盖缺口映射器 — Pure Python stdlib MCP plugin using `ast.parse` only to cross-map source functions and classes against unit-test symbol references, identify untested changed symbols, and prioritize test-writing backlog by complexity and sensitivity.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `map_symbols_to_tests` | Cross-map source functions/classes against test calls and imports via Python AST. | 通过 AST 将源码函数/类与测试文件中的调用和引用进行交叉映射。 |
| `find_changed_test_gaps` | Filter coverage gaps specifically to symbols marked as changed in a review/diff. | 聚焦评审/变更涉及的符号，筛选未被引用的测试覆盖缺口。 |
| `rank_test_priorities` | Score untested symbols by branch complexity, public visibility, and sensitivity cues. | 综合分支复杂度、公共可见性与敏感关键词对补测优先级排序。 |
| `render_gap_report` | Generate a Markdown gap summary with coverage percentage and top missing tests. | 生成含引用覆盖率与重点缺口清单的 Markdown 报告。 |

## CLI Usage / 命令行用法

```bash
python -m src.test_cov_gap_map --list-tools
python -m src.test_cov_gap_map --tool map_symbols_to_tests --args '{"sources":{"app.py":"def calc(x):\n    return x + 1\n"},"tests":{"test_app.py":"def test_calc():\n    assert calc(1) == 2\n"}}'
```

## Testing / 运行测试

```bash
python -m pytest -q
```

## Zero-Trust Notes / 零信任说明

- Pure Python 3.12 standard library only (`argparse`, `ast`, `json`, `typing`).
- Strictly parses text via `ast.parse`; zero code execution, filesystem, or network access.
