# code-magic-nums — Magic Numbers & Hardcoded Literal Auditor / 魔法数字与硬编码常量 AST 审计器

Pure Python 3.12 stdlib MCP plugin that statically scans Python ASTs for unnamed magic numbers and repeated numeric literals, automatically ignoring module-level UPPER_CASE constants, Enum definitions, benign values (`0`, `1`, `-1`, `2`), and default values.

纯 Python 3.12 标准库实现的 MCP 插件，通过 `ast.parse` 静态检测 Python 源码中的魔法数字与重复硬编码数值常量，自动排除顶层大写常量、枚举类与常见基础数值（`0`, `1`, `-1`, `2`）并建议提取常量名。

## Tools / 工具列表

| Tool | Description | 说明 |
|---|---|---|
| `scan_magic_numbers` | Detect unnamed magic numeric literals with line numbers, context, and repeat counts | 检测代码中的魔法数字并附带行号、上下文与重复次数 |
| `group_repeated_literals` | Group numeric literals appearing multiple times as top extraction candidates | 聚合重复出现的数值常量作为优先提取目标 |
| `suggest_named_constants` | Propose UPPER_CASE constant declarations for high-priority magic numbers | 为高频/可疑魔法数字建议语义化常量定义 |
| `render_magic_report` | Generate a Markdown magic-number audit report with extraction suggestions | 生成包含热点常量与重构建议的 Markdown 报告 |

## CLI Usage / 命令行用法

```bash
python -m src.code_magic_nums --list-tools
python -m src.code_magic_nums --tool scan_magic_numbers --args '{"source":"def check(age):\n    return age > 3600\n"}'
```
