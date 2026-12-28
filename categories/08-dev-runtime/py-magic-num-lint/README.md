# Python Magic Literals & Maintainability Linter / Python 魔法数字与字面量审计器

Pure-Python 3.12 stdlib AST maintainability linter for unnamed magic numbers, repeated string literals, nested ternaries, and long unpacking assignments.
纯 Python 3.12 标准库 AST 可维护性审计插件，检测未命名魔法数字、重复字符串字面量、嵌套三元表达式与过长解包赋值。

- Homepage: <https://superai.fan/plugins/py-magic-num-lint>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Magic Number Detection (`MN001`)**: Flags unnamed numeric literals inside expressions/branches while ignoring trivial constants (`0`, `1`, `-1`, `2`, `100`) and uppercase module constants.
  **魔法数字检测**：识别未具名的数值字面量，自动忽略常见平凡值与模块级大写常量。
- **Duplicate String Literals (`MN002`)**: Detects string constants repeated 3+ times across a module (excluding docstrings) and suggests `UPPER_SNAKE_CASE` constant extraction.
  **重复字符串检测**：识别多次重复出现的字面量并建议提取为常量。
- **Nested Ternaries & Long Unpacks (`MN003`–`MN005`)**: Flags chained/nested conditional expressions (`a if x else (b if y else c)`), long tuple unpacking (`>4` targets), and overly long single-line literals.
  **嵌套三元与过长解包**：识别影响可读性的嵌套条件表达式与多目标解包赋值。
- **Refactor Suggestions**: Generates suggested module-level constant definitions ready to copy into code.
  **常量重构建议**：自动生成可复用的模块级常量声明草案。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `audit_literals` | Run all checks (`MN001`–`MN005`) on one Python source string. |
| `find_magic_numbers` | Find only unnamed numeric literals (`MN001`). |
| `find_duplicate_strings` | Find repeated non-docstring string literals (`MN002`). |
| `suggest_constants` | Generate suggested `UPPER_SNAKE_CASE` constant declarations from detected smells. |
| `audit_files` | Batch-audit multiple Python source files with aggregate grades. |

## CLI Usage / 命令行用法

```bash
python -m src.py_magic_num_lint --list-tools
python -m src.py_magic_num_lint --tool find_magic_numbers --args '{"source": "def fee(x):\n    return x * 0.0825\n"}'
```

## Python API Example / Python 调用示例

```python
from src.py_magic_num_lint import handle_tool

out = handle_tool("audit_literals", {"source": "def retry():\n    return 3600\n"})
print(out["ok"], out["result"]["finding_count"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
