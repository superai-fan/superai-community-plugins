# Python Regex Performance & ReDoS Linter / Python 正则回溯与 ReDoS 审计器

Pure-Python 3.12 stdlib static analyzer for regex catastrophic backtracking (ReDoS), nested quantifiers, and flag pitfalls.
纯 Python 3.12 标准库正则表达式灾难性回溯（ReDoS）与性能风险静态审计插件。

- Homepage: <https://superai.fan/plugins/py-regex-perf-lint>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **AST-Based Pattern Inspection**: Parses regexes with Python stdlib `re._parser` (never runs adversarial matching!) to detect nested quantifiers (`(a+)+`), overlapping alternations (`(a|a)+`), and unbounded dot-stars (`.*.*`).
  **安全静态解析**：基于标准库解析器检查嵌套量词、重叠分支与多段无界通配，不执行危险匹配。
- **Quantifier & Flag Audit**: Checks greedy `.*`, missing anchors, backreferences under quantifiers, and global inline flags (`(?i)`, `(?s)`).
  **量词与标志检查**：识别贪婪通配、缺少锚点、量词内反向引用与内联标志风险。
- **Source Code Scanner**: Scans Python AST for `re.compile`/`re.match`/`re.search`/`re.sub` literal patterns across files.
  **源码批量扫描**：自动提取 Python 源码中的字面量正则调用并批量评估。
- **Hardening Suggestions**: Outputs safer linear-time or atomic-group / negated-class rewrite hints.
  **加固改写建议**：提供否定字符类、原子组 `(?>...)` 与长度限制改写指引。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `audit_pattern` | Statically analyze a single regex pattern for ReDoS and backtracking risks. |
| `audit_patterns` | Batch-analyze multiple named regex patterns and rank by risk score. |
| `scan_python_source` | Extract literal regex calls from Python source via AST and audit each one. |
| `suggest_hardening` | Provide targeted non-backtracking rewrite hints for a regex pattern. |
| `explain_rule` | Explain a rule code (`RX001`–`RX007`) or list all rules. |

## CLI Usage / 命令行用法

```bash
python -m src.py_regex_perf_lint --list-tools
python -m src.py_regex_perf_lint --tool audit_pattern --args '{"pattern": "(a+)+$"}'
```

## Python API Example / Python 调用示例

```python
from src.py_regex_perf_lint import handle_tool

out = handle_tool("audit_pattern", {"pattern": "(a+)+$"})
print(out["ok"], out["result"]["risk_level"], out["result"]["risk_score"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
