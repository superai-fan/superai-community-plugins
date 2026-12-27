# CISA-KEV & EPSS Vulnerability Triage Matrix / CISA-KEV 与 EPSS 漏洞优先级分诊矩阵

Offline vulnerability prioritization engine combining CISA Known Exploited Vulnerabilities (KEV) flags, EPSS-style exploit probabilities, asset criticality, network exposure, and SSVC-inspired remediation decisions (`act`, `attend`, `track_star`, `track`). Pure Python 3.12 stdlib, zero network calls.

离线漏洞优先级分诊引擎：融合 CISA KEV 在野利用标记、EPSS 风格利用概率、资产关键度、网络暴露面与 SSVC 决策树（`act`/`attend`/`track_star`/`track`）并自动生成修复 SLA 期限。纯 Python 3.12 标准库实现，零网络调用。

## Features / 核心功能

- **SSVC-Style Decisioning**: Map exploitation state (`active`/`poc`/`none`), exposure (`internet`/`internal`/`isolated`), and asset criticality into `act`, `attend`, `track_star`, or `track`.
- **Composite Priority Score**: Combine KEV boost, EPSS probability, CVSS base score, asset tier, and exposure multiplier (0-100 scale).
- **SLA Deadline Tracking**: Calculate remediation deadlines, due-soon flags, and overdue breaches against policy windows.
- **Batch Queue Ranking**: Prioritize an entire backlog of findings into patch-sprint waves with noise-reduction metrics.
- **Ransomware Flag Escalation**: Automatically escalate known ransomware-linked KEV advisories to immediate `act` SLA.

## Tools / 工具列表

| Tool | Description (EN / ZH) |
| --- | --- |
| `prioritize_finding` | Score and assign SSVC verdict to a single finding / 对单条漏洞执行评分与 SSVC 分级 |
| `rank_vulnerability_queue` | Rank a batch of findings into prioritized patch waves / 批量排序漏洞并输出修复波次 |
| `evaluate_kev_slas` | Track KEV remediation deadlines and overdue items / 核验 KEV 漏洞修复期限与逾期项 |
| `simulate_epss_cutoff` | Measure queue reduction and KEV recall across EPSS cutoffs / 扫描 EPSS 阈值过滤效率 |
| `get_sla_policy` | Inspect built-in SLA window matrix by SSVC action / 查看内置 SSVC 修复 SLA 策略 |

## CLI Usage / 命令行用法

```bash
python -m src.cisa_kev_triage --list-tools
python -m src.cisa_kev_triage --tool prioritize_finding --args '{"finding":{"cve":"CVE-2026-0001","in_kev":true,"epss":0.85,"cvss":9.8,"exposure":"internet","asset_criticality":"high"}}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

res = handle_tool(
    "rank_vulnerability_queue",
    {
        "findings": [
            {"cve": "CVE-2026-1001", "in_kev": True, "epss": 0.9, "cvss": 9.8, "exposure": "internet", "asset_criticality": "critical"},
            {"cve": "CVE-2026-1002", "in_kev": False, "epss": 0.01, "cvss": 5.3, "exposure": "isolated", "asset_criticality": "low"},
        ]
    },
)
print(res["ok"], res["result"]["queue"][0]["cve"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
