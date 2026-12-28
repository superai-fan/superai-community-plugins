# JQ Path Query Engine / JSON 路径与 jq 查询引擎

Pure-Python 3.12 stdlib JSON path and jq-lite query, pipeline, and immutable patching engine with zero external dependencies and zero network calls.
纯 Python 3.12 标准库 JSON 路径与 jq-lite 查询、管道转换及不可变补丁引擎，零第三方依赖、零联网调用。

- Homepage: <https://superai.fan>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Path Traversal**: Dot notation (`.a.b`), quoted keys (`."x.y"`, `.["x.y"]`), array indexing (`[0]`, `[-1]`), slicing (`[1:4]`, `[::2]`), wildcards (`.*`, `[*]`), and recursive descent (`..`, `..id`).
  **路径遍历**：支持点号、带引号键名、数组索引与负索引、切片、通配符以及递归下降。
- **Filter Predicates**: Inline filters `[?(expr)]` and `select(expr)` supporting `==`, `!=`, `<`, `<=`, `>`, `>=`, `contains`, `startswith`, `endswith`, `exists`, plus `and` / `or` / `not`.
  **条件过滤**：支持多种比较与文本匹配运算符及布尔逻辑组合。
- **Pipelines & Projections**: Chain stages with `|` including `map(...)`, `select(...)`, `sort`, `sort_by(...)`, `group_by(...)`, `unique`, `unique_by(...)`, `keys`, `values`, `length`, `flatten`, `reverse`, `first`, `last`, `type`, `min`, `max`, `add`, and `has(...)`.
  **管道与投影**：支持完整的常用数据转换与聚合算子链式调用。
- **Immutable Patching & Inspection**: Set/delete values by path on deep-copied data, inspect all leaf paths and types, and validate expressions into structured AST stages.
  **不可变补丁与结构探查**：支持按路径安全写入/删除、枚举叶子路径以及校验查询表达式语法。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `query_json` | Run a jq-lite or JSON path pipeline expression against JSON data. |
| `run_pipeline` | Execute an ordered list of pipeline stage expressions and return final + trace results. |
| `patch_json_path` | Apply immutable `set`, `delete`, or `append` operations by path. |
| `inspect_paths` | Enumerate all leaf paths, value types, depth, and key statistics for a JSON document. |
| `validate_expression` | Parse and validate a query expression into structured AST stages. |

## CLI Usage / 命令行用法

```bash
python -m src.jq_path_query --list-tools
python -m src.jq_path_query --tool query_json --args '{"data": {"items": [{"id": 1, "score": 90}, {"id": 2, "score": 70}]}, "expression": ".items | select(.score > 80) | .id"}'
```

## Python API Example / Python 调用示例

```python
from src.jq_path_query import handle_tool

out = handle_tool(
    "query_json",
    {"data": {"users": [{"name": "Ada", "age": 36}, {"name": "Lin", "age": 28}]}, "expression": ".users | sort_by(.age) | map(.name)"},
)
print(out["ok"], out["result"]["results"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
