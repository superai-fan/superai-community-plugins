---
name: privacy-dpia-skill
description: Data Protection Impact Assessment (DPIA) workflow skill: map data subjects, fields, and processors; score likelihood-by-impact risk matrices; verify safeguards; evaluate DPO gates; and render DPIA sign-off documents. / 数据保护影响评估（DPIA）工作流技能包。
---

# Privacy DPIA Workflow Skill / 隐私影响评估技能包

Use this skill when launching features or pipelines that process personal or sensitive data and require a structured **Data Protection Impact Assessment (DPIA)**.
在新功能上线或数据处理流程涉及个人/敏感信息、需要开展**数据保护影响评估（DPIA）**时使用本技能。

## Core Principles / 核心原则

1. **Purpose Limitation & Minimization / 目的限制与最小化**: Collect only fields strictly required for a documented lawful basis.
2. **Bounded Retention / 明确保存期限**: Every dataset carries a finite retention period and automated deletion/anonymization path.
3. **Quantified Residual Risk / 量化剩余风险**: Score inherent risk (`likelihood × impact`, 1-25) and reduce only where verified safeguards exist.
4. **DPO Oversight for High Risk / 高风险升级审批**: Escalate unresolved high/critical residual risks to privacy/legal reviewers before launch.

## Recommended Workflow / 推荐工作流

1. **Map Data Inventory (`map_data_inventory`)**: Document data subjects, fields (`public`/`internal`/`pii`/`sensitive_pii`), lawful basis, retention days, and processors.
2. **Score Risk Matrix (`score_risk_matrix`)**: Evaluate inherent and residual risk (`low`/`medium`/`high`/`critical`) across `likelihood` (1-5) × `impact` (1-5).
3. **Verify Safeguards (`verify_safeguards`)**: Check encryption, RBAC, minimization, DSR deletion path, audit logging, pseudonymization, and retention enforcement.
4. **Evaluate DPIA Gate (`evaluate_dpia_gate`)**: Determine `approved`, `conditional_approval`, `dpo_review_required`, or `blocked`.
5. **Emit Sign-Off Doc (`render_dpia_signoff`)**: Render a complete Markdown DPIA sign-off document ready for compliance records.

## Example / 示例

```python
from src.privacy_dpia_skill import handle_tool

risk = handle_tool(
    "score_risk_matrix",
    {"risks": [{"title": "Unauthorized profile export", "likelihood": 3, "impact": 4, "mitigation_reduction": 2}]},
)
print(risk["result"]["items"][0]["residual_level"])
```
