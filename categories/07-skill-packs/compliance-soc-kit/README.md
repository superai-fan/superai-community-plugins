# SOC2 & ISO27001 Readiness Review Kit / SOC2/ISO27001 合规审计准备技能包

Offline audit-evidence and SOC 2/ISO 27001 readiness review skill built with pure Python 3.12 stdlib and zero network calls.

基于纯 Python 3.12 标准库的离线 SOC 2/ISO 27001 合规审计准备技能包，零网络调用，覆盖范围界定、控制负责人、自动化取证占比、豁免台账治理与访谈演练清单。

## Features / 核心特性
- **Scope & owner auditor**: Check system inventory, subprocessor list, named control owners, and observation-window boundaries.
- **Evidence automation scorer**: Compute automated %, freshness %, and timestamped proof ratios across controls.
- **Exception & waiver checker**: Flag unapproved exceptions, missing compensating controls, and expired waivers.
- **Walkthrough prep builder**: Emit tailored prep checklists for `soc2_type2` or `iso27001`.
- **Markdown readiness report**: Combine all checks into an executive audit-readiness report.

## Tools / 工具列表
| Tool | Description |
| --- | --- |
| `audit_scope_and_owners` | Audit scope boundaries, system/vendor lists, and named control owners. |
| `audit_evidence_automation` | Score automated vs manual evidence, freshness, and immutable timestamps. |
| `audit_exceptions_waivers` | Check approvals, compensating controls, and expiry on policy waivers. |
| `build_walkthrough_prep` | Build an auditor walkthrough preparation checklist (`soc2_type2` / `iso27001`). |
| `render_compliance_review` | Render a Markdown SOC 2/ISO 27001 readiness review report. |

## CLI Usage / 命令行用法
```text
python -m src.compliance_soc_kit --list-tools
python -m src.compliance_soc_kit --tool build_walkthrough_prep --args '{"framework":"soc2_type2"}'
```

## Python API / Python 调用示例
```python
from src.compliance_soc_kit import handle_tool

res = handle_tool(
    "audit_evidence_automation",
    {"controls": [{"id": "CC6.1", "automated": True, "fresh": True, "timestamped": True}]},
)
print(res["result"]["status"])
```

## License / 许可证
MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
