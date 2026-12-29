# SIEM Sigma Rule Linter & Matcher / SIEM Sigma 检测规则审计与匹配器

Pure-Python 3.12 stdlib offline Sigma-lite detection rule linter, condition parser, and JSON event matcher.
纯 Python 3.12 标准库离线 Sigma-lite 检测规则审计、安全条件求值与日志事件匹配插件。

- Homepage: <https://superai.fan/plugins/siem-sigma-lint>
- License: MIT

## Features / 核心功能

- **Rule Schema & Hygiene Lint**: Validates `title`, `id`, `status`, `level`, `logsource`, `detection`, `condition`, and field modifiers (`contains`, `startswith`, `endswith`, `re`, `all`).
  **规则结构与规范审计**：校验元数据、日志源、检测块、布尔条件及常见修饰符。
- **Safe Boolean Condition Parser**: Pure recursive-descent parser for `and`, `or`, `not`, parentheses, and `1 of <prefix>*` / `all of them` without dynamic code evaluation.
  **安全条件表达式求值**：纯递归下降解析逻辑运算符与通配选择语法，零动态代码执行。
- **Offline JSON Event Matching**: Matches batches of JSON log events against a Sigma-lite rule and reports hit indices and matched selection names.
  **离线日志事件匹配**：针对 JSON 日志批量执行规则验证并反馈命中明细。
- **False-Positive Risk Scoring**: Flags overly short/generic substrings, missing filters, missing `logsource`, and unanchored wildcards with FP risk tiers.
  **误报风险评估**：识别短字符串通配、缺失过滤条件与缺失日志源等高误报隐患。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `lint_sigma_rule` | Validate a Sigma-lite rule object for syntax, modifiers, and quality gaps. |
| `match_events` | Safely match a list of JSON log events against a Sigma-lite rule. |
| `evaluate_rule_fp_risk` | Estimate false-positive risk score and suggest tuning filters. |
| `compile_condition` | Parse and validate a Sigma condition expression into an AST. |
| `batch_lint_rules` | Lint multiple Sigma-lite rules and emit aggregate compliance summary. |

## CLI Usage / 命令行用法

```bash
python -m src.siem_sigma_lint --list-tools
python -m src.siem_sigma_lint --tool compile_condition --args '{"condition": "selection and not filter", "selections": ["selection", "filter"]}'
```

## Python API Example / Python 调用示例

```python
from src.siem_sigma_lint import handle_tool

out = handle_tool("compile_condition", {
    "condition": "selection and not filter",
    "selections": ["selection", "filter"],
})
print(out["ok"], out["result"]["valid"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
