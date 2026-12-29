# Prompt Template Static QA / 多格式提示词模板检查器

Pure-Python 3.12 stdlib static linter for multi-syntax prompt templates (`{var}`, `{{var}}`, `$var`, `${var}`): checks brace balance, mixed syntax, unused/missing variables, unescaped user-input slots, duplicate lines, and token budgets.
纯 Python 3.12 标准库多格式提示词模板检查器，支持 `{var}`、`{{var}}` 与 `$var` 占位符语法，检测括号失衡、混用风格、缺失/冗余变量、未隔离槽位及重复指令。

- Homepage: <https://superai.fan/plugins/prompt-template-qa>
- License: MIT

## Features / 核心功能

- **Multi-Syntax Parsing**: Detects single-brace (`{var}`), mustache (`{{var}}`), dollar (`$var`), and braced-dollar (`${var}`) placeholders and flags accidental style mixing.
  **多语法识别**：统一识别单花括号、双花括号与美元符占位符，并告警风格混用。
- **Brace & Fence Balance**: Catches unmatched `{`/`}`, `{{`/`}}`, and unclosed markdown triple-backtick fences.
  **括号与代码围栏平衡**：检测未闭合花括号与 Markdown 代码块围栏。
- **Variable Parity & Escaping**: Compares template vars against declared inputs and flags raw untrusted-looking slots (`user_input`, `query`, `doc`, `context`) missing delimiter tags.
  **变量对齐与隔离检查**：比对模板变量与声明清单，标记缺少分隔标签的外部输入槽位。
- **Duplicate Directive & Token Budget**: Flags repeated instruction lines and compares static + sample-filled token estimates against a target budget.
  **重复指令与预算评估**：识别重复规则行并估算模板基础及填充后 Token 开销。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `lint_template` | Run full syntax, brace, variable, escaping, duplicate, and budget QA on a template. |
| `extract_variables` | Extract placeholders by syntax family and detect mixed placeholder conventions. |
| `check_brace_balance` | Validate `{}`/`{{}}` and markdown code-fence balance with exact error positions. |
| `estimate_template_budget` | Estimate static template tokens plus projected tokens under sample variable sizes. |

## CLI Usage / 命令行用法

```bash
python -m src.prompt_template_qa --list-tools
python -m src.prompt_template_qa --tool lint_template --args '{"template": "Summarize <doc>{{doc}}</doc> for {{user}}.", "declared_vars": ["doc", "user"]}'
```

## Python API Example / Python 调用示例

```python
from src.prompt_template_qa import handle_tool

out = handle_tool("extract_variables", {"template": "Hi {{name}}, topic={topic}, id=$req_id"})
print(out["ok"], out["result"]["mixed_syntax"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
