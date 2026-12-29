# py-match-audit — Python Structural Pattern & Branch QA / Python 分支冗余与模式匹配静态审计器

Pure Python 3.12 stdlib MCP plugin that statically inspects Python `if`/`elif` chains and `match`/`case` statements via `ast.parse` to detect duplicate conditions, constant-condition dead branches, shadowed wildcard cases, missing fallbacks, and deep nesting.

纯 Python 3.12 标准库实现的 MCP 插件，通过 `ast.parse` 静态审计 Python `if`/`elif` 与 `match`/`case` 分支结构，识别重复条件、恒真/恒假死分支、被通配符遮蔽的 case、缺失兜底分支与过深嵌套。

## Tools / 工具列表

| Tool | Description | 说明 |
|---|---|---|
| `audit_branches` | Scan `if/elif` chains and `match/case` blocks for duplicates, dead branches, and missing fallbacks | 审计 `if/elif` 与 `match/case` 中的重复条件、死分支与缺失兜底 |
| `inspect_match_blocks` | Summarize all Python `match/case` blocks with case count, guards, and wildcard coverage | 汇总所有 `match/case` 块的分支数、守卫条件与通配符覆盖 |
| `score_branch_clarity` | Compute a 0–100 branch clarity score and A–F grade | 按缺陷密度计算分支清晰度得分与 A–F 等级 |
| `render_branch_report` | Render a Markdown branch audit report with findings and grade | 生成包含分支问题明细与评级的 Markdown 报告 |

## CLI Usage / 命令行用法

```bash
python -m src.py_match_audit --list-tools
python -m src.py_match_audit --tool audit_branches --args '{"source":"def f(val):\n    match val:\n        case _:\n            return 0\n        case 1:\n            return 1\n"}'
```
