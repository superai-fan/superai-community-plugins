# py-dataclass-lint — Python Dataclass & Mutable-Field AST QA / Python Dataclass 可变字段与槽位 AST 审计器

Pure Python 3.12 stdlib MCP plugin that statically inspects Python `@dataclass` definitions via `ast.parse` for mutable defaults missing `default_factory`, `frozen`/`eq`/`unsafe_hash` pitfalls, missing `slots=True`, mutable fields inside frozen classes, and `__post_init__` mutation checks.

纯 Python 3.12 标准库实现的 MCP 插件，通过 `ast.parse` 静态审计 Python `@dataclass` 定义，检测缺失 `default_factory` 的可变默认值、`frozen`/`eq`/`unsafe_hash` 隐患、缺失 `slots=True` 与 `__post_init__` 赋值风险。

## Tools / 工具列表

| Tool | Description | 说明 |
|---|---|---|
| `inspect_dataclasses` | Extract all `@dataclass` classes, decorator flags, fields, and `__post_init__` presence | 提取所有 `@dataclass` 类、装饰器参数、字段与 `__post_init__` 信息 |
| `audit_dataclass_issues` | Flag mutable defaults, hash/frozen pitfalls, field-ordering issues, and missing slots | 审计可变默认值、哈希/冻结陷阱、字段顺序与槽位缺失 |
| `suggest_dataclass_fixes` | Emit concrete suggested fixes for each dataclass finding | 为每项问题输出可直接应用的修复建议 |
| `render_dataclass_report` | Generate a Markdown audit report summarizing dataclass health and findings | 生成包含数据类清单与问题汇总的 Markdown 报告 |

## CLI Usage / 命令行用法

```bash
python -m src.py_dataclass_lint --list-tools
python -m src.py_dataclass_lint --tool audit_dataclass_issues --args '{"source":"from dataclasses import dataclass\n@dataclass\nclass Item:\n    tags: list[str] = []\n"}'
```
