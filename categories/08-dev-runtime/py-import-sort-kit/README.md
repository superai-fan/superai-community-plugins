# Python Import Sort & Export Kit / Python 导入排序与导出校验工具

Pure-Python 3.12 stdlib AST-aware import classifier, PEP 8 / isort-style sorter, hygiene linter, and `__all__` consistency verifier.
纯 Python 3.12 标准库 AST 导入分类、PEP 8 规范排序、导入卫生检查与 `__all__` 一致性校验插件。

- Homepage: <https://superai.fan/plugins/py-import-sort-kit>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Stdlib/Third-Party/Local Classification**: Uses Python 3.12 `sys.stdlib_module_names` plus configurable `first_party` package prefixes to group imports cleanly (`__future__`, stdlib, third-party, first-party).
  **精准分组分类**：基于 `sys.stdlib_module_names` 与自定义本地包前缀区分四组导入。
- **Deterministic Sorter**: Deduplicates repeated imports, merges `from x import ...` entries, and emits sorted PEP 8 / isort-style import blocks.
  **确定性排序**：合并去重重复导入，生成规范排序的导入块。
- **Import Hygiene Audit**: Flags wildcard `import *`, duplicate imports, unused bindings (respecting `__all__` and `TYPE_CHECKING`), and ungrouped order issues.
  **导入卫生审计**：识别通配符导入、重复导入、未使用绑定及排序偏差。
- **`__all__` Consistency Verifier**: Verifies that every name in `__all__` is actually defined or imported, flags duplicates, and suggests public exports.
  **导出清单校验**：检查 `__all__` 缺失/重复/未定义符号并给出补全建议。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `classify_imports` | Group top-level imports into `future`, `stdlib`, `third_party`, and `first_party`. |
| `sort_imports` | Return a deterministically sorted, deduplicated PEP 8 import block. |
| `audit_import_hygiene` | Detect wildcard, duplicate, unused, and out-of-order imports. |
| `verify_dunder_all` | Check `__all__` exports against module-level definitions and imports. |
| `check_sort_needed` | Compare current top-level imports against canonical sorted order. |

## CLI Usage / 命令行用法

```bash
python -m src.py_import_sort_kit --list-tools
python -m src.py_import_sort_kit --tool sort_imports --args '{"source": "import sys\nimport json\n"}'
```

## Python API Example / Python 调用示例

```python
from src.py_import_sort_kit import handle_tool

out = handle_tool("sort_imports", {"source": "import sys\nimport os\n"})
print(out["ok"], out["result"]["sorted_block"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
