# WAF & Rate-Limit Rule Auditor / WAF 与限流规则静态审计器

Pure-Python 3.12 stdlib offline WAF and rate-limit rule-set static auditor.
纯 Python 3.12 标准库离线 WAF 与限流规则集静态审计与请求模拟插件。

- Homepage: <https://superai.fan/plugins/waf-rule-audit>
- License: MIT

## Features / 核心功能

- **Shadowing & Bypass Detection**: Analyzes ordered WAF rules to pinpoint overly broad `allow` rules placed ahead of `block`/`challenge` rules, duplicate matches, and unreachable entries.
  **遮蔽与绕过检测**：按优先级检测宽泛 `allow` 规则遮蔽后续 `block`/`challenge` 规则及不可达条目。
- **ReDoS Static Analyzer**: Detects nested quantifiers, overlapping alternation quantifiers, repeated dot-star spans, and invalid regex syntax.
  **正则 ReDoS 静态分析**：识别嵌套量词、重叠分支量词与多重通配符回溯风险。
- **Rate-Limit Hygiene Scoring**: Evaluates request thresholds, window sizes, key granularity, and burst ceilings for login/API/global endpoints.
  **限流策略评分**：检查登录、API 与全局路径的阈值、时间窗口、限流键维度与突发上限。
- **Request Verdict Simulator**: Evaluates sample HTTP requests (`path`, `method`, `header`, `query`) against prioritized rules with match trace.
  **请求命中模拟**：按优先级轨迹模拟请求处置结果与命中的规则 ID。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `audit_waf_rules` | Audit a prioritized WAF rule set for bypasses, shadowing, ReDoS, and hygiene. |
| `check_regex_redos` | Inspect regex patterns for catastrophic backtracking (ReDoS) cues. |
| `detect_bypass_and_shadows` | Find allow-bypass and rule-shadowing pairs across ordered WAF rules. |
| `simulate_request` | Simulate first-match WAF verdict for a sample HTTP request object. |
| `score_rate_limits` | Evaluate rate-limit rule thresholds, windows, and endpoint coverage. |

## CLI Usage / 命令行用法

```bash
python -m src.waf_rule_audit --list-tools
python -m src.waf_rule_audit --tool check_regex_redos --args '{"patterns": ["(a+)+$"]}'
```

## Python API Example / Python 调用示例

```python
from src.waf_rule_audit import handle_tool

out = handle_tool("check_regex_redos", {"patterns": ["^[a-z0-9_-]{1,32}$", "(a+)+$"]})
print(out["ok"], out["result"]["flagged_count"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
