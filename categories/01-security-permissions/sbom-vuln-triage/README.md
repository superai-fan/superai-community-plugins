# SBOM Vulnerability Triage & VEX Evaluator / SBOM 漏洞分诊与 VEX 评估器

Offline VEX (Vulnerability Exploitability eXchange) evaluator and SBOM reachability triage toolkit built with pure Python 3.12 standard library. Zero network access.

纯 Python 3.12 标准库实现的离线 VEX（漏洞可利用性交换）评估与 SBOM 可达性分诊工具，零网络调用。

## Features / 核心功能

- **VEX Statement Evaluation**: Validate OpenVEX-style statuses (`affected`, `not_affected`, `fixed`, `under_investigation`), check required justifications/action statements, and resolve duplicate `(vuln_id, purl)` statements deterministically.
- **SBOM Advisory Triage**: Merge SBOM components, advisories, VEX statements, and reachability findings into prioritized actionable vs. suppressed buckets with residual risk scoring.
- **Reachability Suppression**: Match advisory affected symbols against entry-point reachability data to suppress non-reachable noise safely.
- **SLA Exposure Tracking**: Compute advisory age, SLA deadline, overdue days, breach counts, and compliance rate against severity-based SLA windows.
- **VEX Template Generation**: Produce ready-to-review OpenVEX-style JSON documents for triaged findings.

## Tools / 工具列表

| Tool | Description (EN / ZH) |
| --- | --- |
| `evaluate_vex_statements` | Validate and resolve VEX statements by `(vuln_id, purl)` / 校验并合并 VEX 声明 |
| `triage_sbom_advisories` | Merge SBOM, advisories, VEX, and reachability / 合并 SBOM、通告、VEX 与可达性 |
| `check_reachability_suppression` | Determine reachable vs. unreachable advisories / 评估符号可达性与抑制比例 |
| `compute_sla_exposure` | Calculate SLA deadlines, breaches, and compliance / 计算 SLA 逾期与暴露风险 |
| `generate_vex_template` | Generate an OpenVEX-style JSON template / 生成 OpenVEX 风格模板文档 |

## CLI Usage / 命令行用法

```bash
python -m src.sbom_vuln_triage --list-tools
python -m src.sbom_vuln_triage --tool evaluate_vex_statements --args '{"statements":[{"vuln_id":"CVE-2026-0001","purl":"pkg:pypi/demo@1.0.0","status":"not_affected","justification":"component_not_present","timestamp":"2026-01-10T00:00:00Z"}]}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

res = handle_tool(
    "compute_sla_exposure",
    {
        "as_of": "2026-02-01",
        "findings": [
            {
                "vuln_id": "CVE-2026-1001",
                "purl": "pkg:pypi/sample@1.2.3",
                "severity": "critical",
                "published_at": "2026-01-01",
                "triage_status": "actionable",
            }
        ],
    },
)
print(res["ok"], res["result"]["breached_count"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
