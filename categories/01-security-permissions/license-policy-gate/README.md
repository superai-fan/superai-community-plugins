# SPDX License Policy Gate / SPDX 许可证兼容性门禁器

Pure-Python 3.12 stdlib SPDX license expression parser, compatibility evaluator, and attribution matrix generator.
纯 Python 3.12 标准库 SPDX 许可证表达式解析、兼容性评估与署名义务矩阵生成插件。

- Homepage: <https://superai.fan/plugins/license-policy-gate>
- License: MIT

## Features / 核心功能

- **SPDX Expression AST Parser**: Full recursive-descent parser for `WITH`, `AND`, `OR`, and nested parentheses following SPDX operator precedence.
  **SPDX 表达式语法树解析**：按 SPDX 优先级递归下降解析 `WITH`、`AND`、`OR` 与嵌套括号。
- **Dual-License Choice Evaluation**: Evaluates `OR` branches to identify the lowest-risk compliant option and flags `AND` obligations across combined dependencies.
  **双许可最优路径评估**：在 `OR` 双许可中筛选低风险合规分支，在 `AND` 组合中叠加义务要求。
- **Distribution Compatibility Matrix**: Validates licenses against target distribution models (`saas`, `binary_closed`, `open_source_mit`, `open_source_apache2`, `open_source_gpl3`).
  **分发模式兼容性校验**：校验闭源分发、SaaS、MIT、Apache-2.0 与 GPL-3.0 项目的兼容性。
- **Attribution & Notice Matrix**: Generates consolidated copyright/notice, source-disclosure, and patent-clause obligations for release review.
  **署名与披露义务矩阵**：汇总版权声明、源码披露、修改标记与专利条款义务。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `parse_spdx_expression` | Parse an SPDX license expression into a structured AST and token list. |
| `classify_license_expr` | Classify license risk category, copyleft strength, and obligations. |
| `check_distribution_compatibility` | Check whether a license expression fits a target distribution model. |
| `evaluate_policy_gate` | Gate a list of dependencies against allow/deny/distribution rules. |
| `generate_attribution_matrix` | Emit notice, source-disclosure, and patent obligation matrix for packages. |

## CLI Usage / 命令行用法

```bash
python -m src.license_policy_gate --list-tools
python -m src.license_policy_gate --tool check_distribution_compatibility --args '{"expression": "MIT OR GPL-3.0-only", "target_model": "binary_closed"}'
```

## Python API Example / Python 调用示例

```python
from src.license_policy_gate import handle_tool

out = handle_tool("parse_spdx_expression", {"expression": "(MIT OR Apache-2.0) AND BSD-3-Clause"})
print(out["ok"], out["result"]["leaf_licenses"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
