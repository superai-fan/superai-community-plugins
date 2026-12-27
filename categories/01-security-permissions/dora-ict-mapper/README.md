# EU DORA ICT Resilience Mapper / 欧盟 DORA ICT 运营韧性映射器

Offline mapper for the EU Digital Operational Resilience Act (DORA). Audits ICT risk-management pillars, major incident reporting timelines (initial/intermediate/final), resilience testing schedules (including TLPT), and third-party ICT provider concentration risk. Pure Python 3.12 stdlib, zero network calls.

离线欧盟《数字运营韧性法案》（DORA）映射器：审计 ICT 风险管理支柱、重大事件分级报告时限、韧性测试计划（含 TLPT）以及第三方 ICT 供应商集中度风险。纯 Python 3.12 标准库实现，零网络调用。

## Features / 核心功能

- **5 DORA Pillars**: Built-in controls spanning `risk_management`, `incident_reporting`, `resilience_testing`, `third_party_risk`, and `information_sharing`.
- **Major Incident Deadlines**: Compute DORA initial (4h after classification / 24h after detection), intermediate (72h), and final (1 month) reporting windows.
- **Concentration Risk (HHI)**: Measure provider dependency shares and Herfindahl-Hirschman Index across critical/important functions.
- **Testing Schedule Audit**: Check annual basic testing and 3-year TLPT cadence across critical business services.
- **Readiness Scorecard**: Compute weighted pillar compliance and prioritize remediation items.

## Tools / 工具列表

| Tool | Description (EN / ZH) |
| --- | --- |
| `list_dora_controls` | List built-in DORA controls by pillar / 按五大支柱列出内置控制项 |
| `evaluate_dora_posture` | Compute pillar and overall DORA readiness score / 计算分支柱与总体就绪度评分 |
| `check_incident_timeline` | Calculate major ICT incident reporting deadlines / 计算重大事件上报时限 |
| `analyze_concentration_risk` | Compute vendor HHI and single-provider risks / 计算第三方 ICT 集中度与单点风险 |
| `audit_testing_schedule` | Verify annual testing and 3-year TLPT cadence / 审计韧性测试与 TLPT 周期 |

## CLI Usage / 命令行用法

```bash
python -m src.dora_ict_mapper --list-tools
python -m src.dora_ict_mapper --tool check_incident_timeline --args '{"classified_at":"2026-03-01T08:00:00Z","as_of":"2026-03-01T10:00:00Z"}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

res = handle_tool(
    "analyze_concentration_risk",
    {
        "functions": [
            {"function": "core-ledger", "critical": True, "provider": "cloud-a", "spend_share": 0.65},
            {"function": "payments", "critical": True, "provider": "cloud-b", "spend_share": 0.35},
        ]
    },
)
print(res["ok"], res["result"]["hhi"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
