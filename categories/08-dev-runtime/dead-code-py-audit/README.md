# Python Dead Code Auditor / Python 死代码与未引用符号审计器

Pure-Python 3.12 stdlib multi-file AST dead-code finder detecting unused private definitions, unused locals/arguments, unreachable statements, shadowed builtins, and empty stubs.
纯 Python 3.12 标准库多文件 AST 死代码检测插件，识别未引用的私有符号、局部冗余变量/参数、不可达语句、内置名称遮蔽及空函数存根。

- Homepage: <https://superai.fan/plugins/dead-code-py-audit>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Unused Private Symbols**: Finds private functions (`_helper`), classes (`_Model`), and module constants defined but never referenced across provided files.
  **未引用私有符号检测**：跨文件扫描未被调用或引用的私有函数、类与变量。
- **Unused Locals & Arguments**: Flags unused local assignments and function parameters (respecting `_`-prefixed intentional discards, `self`/`cls`, and overrides).
  **未使用局部变量与参数**：识别函数内部冗余赋值及未使用的参数。
- **Unreachable Statements**: Detects dead statements placed immediately after `return`, `raise`, `break`, or `continue`.
  **不可达语句定位**：精准发现终止语句后的死代码行。
- **Shadowed Builtins & Empty Stubs**: Flags variables/params shadowing Python builtins (`id`, `list`, `dict`, `type`, etc.) and unimplemented `pass`/`...` stubs.
  **内置遮蔽与空存根**：识别遮蔽内置标识符与空实现存根。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `audit_dead_code` | Run full dead-code audit across a single Python source string. |
| `audit_files` | Cross-file dead-code scan detecting private symbols unused across the entire source map. |
| `find_unreachable` | Detect statements placed after `return`, `raise`, `break`, or `continue`. |
| `find_shadowed_builtins` | Detect parameters, variables, or functions shadowing Python builtins. |
| `find_empty_stubs` | Locate empty functions/classes containing only `pass`, `...`, or docstrings. |

## CLI Usage / 命令行用法

```bash
python -m src.dead_code_py_audit --list-tools
python -m src.dead_code_py_audit --tool audit_dead_code --args '{"source": "def f():\n    return 1\n    x = 2\n"}'
```

## Python API Example / Python 调用示例

```python
from src.dead_code_py_audit import handle_tool

out = handle_tool("find_unreachable", {"source": "def f():\n    return 1\n    x = 2\n"})
print(out["ok"], out["result"]["count"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
