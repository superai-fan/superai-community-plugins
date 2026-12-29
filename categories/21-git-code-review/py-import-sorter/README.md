# PEP 8 & isort Import Grouping Validator (`py-import-sorter`)

Python 导入分组排序与规范静态校验器 — Pure Python stdlib MCP plugin using `ast.parse` and `sys.stdlib_module_names` to verify import block order (`future` -> `stdlib` -> `third_party` -> `local`), alphabetical sorting, duplicate imports, and format canonical sorted import headers.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `classify_imports` | Classify top-level imports into `future`, `stdlib`, `third_party`, and `local` groups. | 将模块顶层导入语句划分为 `future`/`stdlib`/`third_party`/`local` 四组。 |
| `validate_import_order` | Check group order, alphabetical sorting within groups, and duplicate import entries. | 校验分组先后顺序、组内字母序与重复导入问题。 |
| `format_sorted_imports` | Render a canonical PEP 8 / isort-ordered import header block (deduplicated). | 生成去重且符合 PEP 8 / isort 顺序的规范导入头部代码块。 |
| `render_import_audit_report` | Output a Markdown audit report comparing current imports with canonical ordering. | 输出对比当前与规范顺序的 Markdown 导入校验报告。 |

## CLI Usage / 命令行用法

```bash
python -m src.py_import_sorter --list-tools
python -m src.py_import_sorter --tool format_sorted_imports --args '{"source":"import pydantic\nimport os\nfrom __future__ import annotations\n"}'
```

## Testing / 运行测试

```bash
python -m pytest -q
```

## Zero-Trust Notes / 零信任说明

- Pure Python 3.12 standard library only (`argparse`, `ast`, `json`, `sys`, `typing`).
- Strictly parses text via `ast.parse`; zero code execution, filesystem, or network access.
