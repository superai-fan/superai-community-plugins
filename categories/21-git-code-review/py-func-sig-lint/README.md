# py-func-sig-lint — Python Signature, Keyword-Only & Args QA / Python 函数签名参数过多与仅关键字审计器

Pure Python 3.12 stdlib MCP plugin that statically inspects Python function and method signatures via `ast.parse` for excessive positional parameters, boolean-flag traps, mutable default values, missing keyword-only separators, and annotation gaps.

纯 Python 3.12 标准库实现的 MCP 插件，通过 `ast.parse` 静态审计 Python 函数与方法签名，识别位置参数过多、连续布尔参数陷阱、可变默认值、缺少仅关键字分隔符与类型标注缺失。

## Tools / 工具列表

| Tool | Description | 说明 |
|---|---|---|
| `audit_signatures` | Scan functions/methods for parameter bloat, bool-flag traps, mutable defaults, and typing gaps | 扫描函数签名中的参数膨胀、布尔陷阱、可变默认值与类型缺口 |
| `extract_signatures` | Extract normalized metadata (pos/kw args, defaults, return type) for all callables | 提取所有函数与方法的标准化签名元数据 |
| `suggest_kwonly_refactor` | Propose refactored signatures promoting trailing options/flags to keyword-only | 为问题函数生成推荐的 keyword-only 重构签名 |
| `render_signature_report` | Render a Markdown signature quality and refactoring report | 生成包含问题汇总与重构建议的 Markdown 报告 |

## CLI Usage / 命令行用法

```bash
python -m src.py_func_sig_lint --list-tools
python -m src.py_func_sig_lint --tool audit_signatures --args '{"source":"def fetch(url, timeout, retry=True, cache=False, tags=[]):\n    return url\n"}'
```
