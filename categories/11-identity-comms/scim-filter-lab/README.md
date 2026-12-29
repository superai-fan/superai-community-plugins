# SCIM 2.0 Filter Lab / SCIM 2.0 过滤表达式引擎

Pure-Python 3.12 stdlib parser, validator, explainer, and evaluator for RFC 7644 SCIM 2.0 filter expressions including `valuePath`.
纯 Python 3.12 标准库 RFC 7644 SCIM 2.0 过滤表达式解析、校验、解释与求值工具。

- Homepage: <https://superai.fan/plugins/scim-filter-lab>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **RFC 7644 Recursive-Descent Parser**: Supports `eq`, `ne`, `co`, `sw`, `ew`, `pr`, `gt`, `ge`, `lt`, `le`, `and`, `or`, `not`, parentheses, dotted attributes, and `valuePath` bracket expressions.
  **RFC 7644 递归下降解析**：完整支持比较符、布尔逻辑、嵌套括号、点号属性与 `valuePath` 数组条件。
- **Validation & Attribute Allowlist**: Detects syntax errors, unbalanced delimiters, and references to undeclared attributes.
  **校验与属性白名单**：识别语法错误、括号失衡及未允许的属性名。
- **Offline Evaluation & ListResponse**: Matches individual resources or filters batches returning SCIM `ListResponse` counts.
  **离线求值与列表过滤**：直接过滤用户与群组记录并输出匹配统计。
- **Filter Metadata Explanation**: Lists referenced attributes, operators, and AST nesting depth for query auditing.
  **表达式分析解释**：提取引用属性、操作符集合与语法树深度。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `parse_scim_filter` | Parse an RFC 7644 SCIM 2.0 filter expression into an AST. |
| `validate_scim_filter` | Validate syntax and optional attribute allowlist compliance. |
| `evaluate_scim_filter` | Evaluate a SCIM filter expression against one user/group object. |
| `filter_scim_resources` | Filter a list of SCIM resources and return matching entries. |
| `explain_scim_filter` | Summarize referenced attributes, operators, and nesting depth. |

## CLI Usage / 命令行用法

```bash
python -m src.scim_filter_lab --list-tools
python -m src.scim_filter_lab --tool evaluate_scim_filter --args '{"filter_str": "userName sw \"alice\" and active eq true", "resource": {"userName": "alice@example.com", "active": true}}'
```

## Python API Example / Python 调用示例

```python
from src.scim_filter_lab import handle_tool

out = handle_tool("filter_scim_resources", {"filter_str": "active eq true", "resources": [{"userName": "alice", "active": True}]})
print(out["ok"], out["result"]["totalResults"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
