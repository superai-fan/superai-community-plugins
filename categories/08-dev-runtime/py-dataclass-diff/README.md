# Python Dataclass & Schema Differ (`py-dataclass-diff`)

Pure-Python AST schema differ for `@dataclass`, `TypedDict`, and `Enum` models, zero network calls, zero third-party dependencies.

纯 Python AST `@dataclass`、`TypedDict` 与 `Enum` 数据结构差异分析器，零网络调用，零第三方依赖。

## Features / 功能特性

- **Multi-Model AST Extraction**: Extracts fields, type annotations, defaults, `frozen`/`slots` options, and `Enum` members.
- **Breaking Change Classification**: Flags removed models, removed fields, newly required fields, removed defaults, type changes, and removed/re-valued Enum members.
- **Compatible Change Tracking**: Separates added models, optional fields, and new Enum variants cleanly.
- **CI Compatibility Gate**: Produces a boolean `compatible` verdict and breaking-symbol list.
- **Markdown Migration Summary**: Generates a concise release/migration table describing schema evolution.

## Tools / 工具列表

| Tool | Description / 说明 |
|------|--------------------|
| `extract_schemas` | Extract structured dataclass, TypedDict, and Enum definitions from Python source. |
| `diff_schemas` | Compare v1 and v2 Python sources for breaking vs compatible model changes. |
| `check_schema_compat` | Return a concise pass/fail compatibility verdict for CI migration gates. |
| `diff_enum_variants` | Focus on Enum member additions, removals, and value reassignments. |
| `format_schema_report` | Render a Markdown changelog summarizing model and field evolution. |

## CLI Usage / 命令行用法

```bash
python -m src.py_dataclass_diff --list-tools
python -m src.py_dataclass_diff --tool diff_schemas --args '{"old_source": "from dataclasses import dataclass\n@dataclass\nclass Item:\n    id: int\n", "new_source": "from dataclasses import dataclass\n@dataclass\nclass Item:\n    id: str\n    tag: str = \"v1\"\n"}'
```

## Python API Example / Python API 示例

```python
from src import PLUGIN_ID, handle_tool

v1 = "from enum import Enum\nclass Status(Enum):\n    OPEN = 'open'\n    CLOSED = 'closed'\n"
v2 = "from enum import Enum\nclass Status(Enum):\n    OPEN = 'open'\n"

res = handle_tool("diff_schemas", {"old_source": v1, "new_source": v2})
assert res["ok"] is True
print(PLUGIN_ID, res["result"]["breaking_count"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
