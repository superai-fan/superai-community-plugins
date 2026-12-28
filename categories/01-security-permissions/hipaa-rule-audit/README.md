# HIPAA Security & Privacy Rule Auditor / HIPAA 安全与隐私规则审计器

Offline HIPAA Security and Privacy Rule safeguard mapper built with pure Python 3.12 standard library. Evaluates administrative, physical, and technical safeguards, validates Business Associate Agreement (BAA) checklists, and highlights ePHI risk-analysis gaps. Zero network calls.

基于纯 Python 3.12 标准库的离线 HIPAA 安全与隐私规则保障措施映射器，评估管理、物理与技术保障措施，校验商业伙伴协议（BAA）清单并识别 ePHI 风险分析缺口，零网络调用。

## Features / 核心功能

- **3 Safeguard Families**: Built-in catalog of `administrative`, `physical`, and `technical` Security Rule standards distinguishing `required` vs. `addressable` specs.
- **Addressable Justification Audit**: Verify that unimplemented addressable controls carry a documented alternative measure or risk rationale.
- **BAA Checklist Validator**: Audit vendor agreements for required HIPAA clauses (`permitted_uses`, `safeguards`, `breach_notice`, `subcontractor_flowdown`, `termination_return`).
- **Breach Notification Timer**: Evaluate HIPAA 60-day breach notice deadlines and 500-individual reporting thresholds.
- **Compliance Scorecard**: Compute weighted safeguard posture score and prioritized remediation roadmap.

## Tools / 工具列表

| Tool | Description (EN / ZH) |
| --- | --- |
| `list_safeguards` | List built-in HIPAA safeguards by family / 按保障域列出 HIPAA 控制项 |
| `evaluate_safeguards` | Score administrative, physical, and technical controls / 评估三类保障措施合规性 |
| `audit_baa_checklist` | Validate BAA vendor contract clauses and status / 审计 BAA 商业伙伴协议条款 |
| `check_breach_notice` | Check breach-notification deadlines and thresholds / 核验泄露通知期限与阈值 |
| `generate_gap_plan` | Produce prioritized HIPAA remediation checklist / 生成 HIPAA 差距修复计划 |

## CLI Usage / 命令行用法

```bash
python -m src.hipaa_rule_audit --list-tools
python -m src.hipaa_rule_audit --tool list_safeguards --args '{"family":"technical"}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

res = handle_tool(
    "audit_baa_checklist",
    {
        "vendors": [
            {
                "name": "cloud-store",
                "handles_ephi": True,
                "signed": True,
                "clauses": ["permitted_uses", "safeguards", "breach_notice", "subcontractor_flowdown", "termination_return"],
            }
        ]
    },
)
print(res["ok"], res["result"]["compliant"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
