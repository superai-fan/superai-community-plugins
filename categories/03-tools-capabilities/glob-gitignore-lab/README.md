# Glob & Gitignore Lab / Glob 与 Gitignore 规则调试器

Pure-Python 3.12 stdlib `.gitignore` / pathspec glob compiler, path matcher, trace explainer, rule auditor, and simplifier with zero filesystem mutations and zero network calls.
纯 Python 3.12 标准库 `.gitignore` 与 pathspec 通配符规则编译、匹配、解释、冲突审计及精简工具，零磁盘修改、零外部依赖、零联网调用。

- Homepage: <https://superai.fan>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Full Gitignore Semantics**: Supports negation (`!`), recursive double-star (`**/` and `/**`), directory-only (`/`), root-anchored patterns, character classes (`[a-z]`), comments (`#`), and escaped prefixes (`\#`, `\!`).
  **完整 Gitignore 语义**：支持取反、双星递归、目录限定、根锚定、字符集与转义规则。
- **Exact Rule Trace & Parent Check**: Explains every matching rule in order (last-match-wins) and detects files ignored because a parent directory is excluded.
  **精确匹配追踪**：逐条展示命中规则与最终生效行号，并识别父目录级联忽略。
- **Rule Auditing**: Flags duplicate patterns, shadowed/dead rules, trailing whitespace hazards, and unreachable negations inside ignored directories.
  **规则审计**：检测重复规则、被覆盖的死规则、尾随空格隐患及无效取反规则。
- **Rule Simplification**: Cleans redundant blank lines, duplicates, and shadowed identical entries while preserving evaluation order.
  **规则精简**：去除重复及冗余规则，输出更简洁的忽略配置。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `compile_gitignore` | Parse and compile ignore rules into structured metadata and regex expressions. |
| `match_paths` | Test a list of paths against ignore rules with winning rule/line details. |
| `explain_path` | Trace all matching rules and parent-directory checks for a single path. |
| `audit_rules` | Detect duplicate, shadowed, trailing-space, and unreachable negation rules. |
| `simplify_rules` | Deduplicate and normalize ignore rules while preserving match semantics. |

## CLI Usage / 命令行用法

```bash
python -m src.glob_gitignore_lab --list-tools
python -m src.glob_gitignore_lab --tool match_paths --args '{"rules": "*.log\n!important.log\n", "paths": ["app.log", "important.log", "main.py"]}'
```

## Python API Example / Python 调用示例

```python
from src.glob_gitignore_lab import handle_tool

out = handle_tool(
    "explain_path",
    {"rules": "build/\n!build/keep.txt\n", "path": "build/keep.txt"},
)
print(out["ok"], out["result"]["ignored"], out["result"]["reason"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
