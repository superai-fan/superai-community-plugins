# diff-api-surface — Public Export & `__all__` Drift AST Auditor / 模块导出符号与 `__all__` 一致性审计器

Pure Python 3.12 stdlib MCP plugin that statically inspects Python modules via `ast.parse` to verify `__all__` exports exist, flag duplicate or leaked private symbols, and diff public API surfaces across revisions.

纯 Python 3.12 标准库实现的 MCP 插件，通过 `ast.parse` 静态检查 Python 模块的 `__all__` 声明是否真实存在、是否存在重复项或私有符号泄漏，并对比两个版本的公共导出面变更。

## Tools / 工具列表

| Tool | Description | 说明 |
|---|---|---|
| `extract_api_surface` | Extract declared `__all__`, defined public/private symbols, imports, and effective exports | 提取模块 `__all__`、顶层定义、导入与实际导出集合 |
| `audit_dunder_all` | Check missing `__all__` targets, duplicates, private exports, and undeclared public definitions | 检查 `__all__` 缺失目标、重复项、私有泄漏与漏导出符号 |
| `diff_api_surfaces` | Diff two module source snapshots reporting added, removed, and signature-changed exports | 对比新旧源码快照，输出新增、删除及分类变化的导出符号 |
| `render_surface_report` | Generate a Markdown report combining `__all__` audit findings and optional revision diff | 生成包含导出审计与版本差异的 Markdown 报告 |

## CLI Usage / 命令行用法

```bash
python -m src.diff_api_surface --list-tools
python -m src.diff_api_surface --tool audit_dunder_all --args '{"source":"__all__ = [\"alpha\", \"missing\"]\ndef alpha():\n    return 1\n"}'
```
