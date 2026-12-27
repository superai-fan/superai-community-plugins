# CSP Violation Report Triage / CSP 违规报告分诊器

Pure-Python 3.12 stdlib aggregator, noise filter, and policy tuner for Content Security Policy violation reports.
纯 Python 3.12 标准库 Content Security Policy 违规报告聚合、噪音过滤与策略调优插件。

- Homepage: <https://superai.fan>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Dual-Format Parsing**: Parses both legacy `{"csp-report": {...}}` payloads and modern Reporting API arrays (`type: "csp-violation"`).
  **双格式兼容解析**：支持旧版 `csp-report` 对象与现代 Reporting API 数组载荷。
- **Violation Clustering & Noise Filtering**: Groups reports by `(violated_directive, blocked_origin)` and separates browser-extension noise from real regressions.
  **违规聚类与噪音剔除**：按指令与来源聚合事件，自动识别并隔离浏览器扩展注入噪音。
- **Policy Comparison & Tuning**: Cross-checks reports against active CSP headers to detect stale reports, missing origins, and unsafe directives, then proposes minimal tightened diffs.
  **策略比对与收紧建议**：对照现有 CSP 策略识别已修复/过期报告与缺失来源，输出最小化安全收紧差异。
- **Executive Health Summary**: Reports noise ratio, top violated directives, impacted document paths, and prioritized remediation steps.
  **健康度摘要**：统计噪音占比、高频违规指令、受影响页面路径与优先级整改清单。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `parse_csp_reports` | Normalize legacy and Reporting API CSP violation payloads. |
| `cluster_csp_violations` | Cluster reports by directive and origin while isolating extension noise. |
| `triage_against_policy` | Compare violation reports against an active CSP policy header. |
| `recommend_csp_diff` | Propose a minimal tightened CSP policy diff from verified non-noise reports. |
| `summarize_csp_health` | Produce an aggregate CSP violation triage summary and action list. |

## CLI Usage / 命令行用法

```bash
python -m src.csp_report_triage --list-tools
python -m src.csp_report_triage --tool parse_csp_reports --args '{"reports": [{"csp-report": {"effective-directive": "img-src", "blocked-uri": "https://cdn.example.com/a.png"}}]}'
```

## Python API Example / Python 调用示例

```python
from src.csp_report_triage import handle_tool

reports = [{"csp-report": {"violated-directive": "img-src", "blocked-uri": "https://cdn.example.com/logo.png"}}]
out = handle_tool("cluster_csp_violations", {"reports": reports})
print(out["ok"], out["result"]["cluster_count"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
