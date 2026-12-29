# Privacy DPIA Workflow Skill / 隐私影响评估技能包

Pure-Python 3.12 stdlib Data Protection Impact Assessment (DPIA) toolkit covering data-flow mapping, likelihood×impact risk matrices, safeguard verification, approval gates, and sign-off docs.
纯 Python 3.12 标准库实现的数据保护影响评估（DPIA）工作流技能包。

- Homepage: <https://superai.fan/plugins/privacy-dpia-skill>
- License: MIT

## Features / 核心功能

- **Data Inventory Mapping**: Flags missing lawful bases, missing retention windows, and sensitive PII processor disclosures.
  **数据盘点映射**：识别缺失合法性依据、未设保存期限与敏感字段风险。
- **Likelihood × Impact Risk Matrix**: Computes inherent and residual risk scores (1-25) and severity levels (`low`/`medium`/`high`/`critical`).
  **风险矩阵评分**：量化固有风险与采取措施后的剩余风险。
- **Safeguard Verification**: Checks encryption, RBAC, data minimization, DSR deletion path, audit logging, pseudonymization, and retention enforcement.
  **保障措施核验**：按最高敏感度分级核验必选防护措施。
- **DPIA Approval Gate**: Outputs `approved`, `conditional_approval`, `dpo_review_required`, or `blocked`.
  **审批门禁判定**：提示是否需升级至 DPO / 法务评审。
- **Sign-Off Document Export**: Renders a clean Markdown DPIA sign-off document.
  **签核文档导出**：输出规范 Markdown 合规归档报告。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `map_data_inventory` | Map data subjects, fields, lawful basis, retention, and processors. |
| `score_risk_matrix` | Score inherent and residual likelihood×impact privacy risks. |
| `verify_safeguards` | Verify required technical and organizational safeguards. |
| `evaluate_dpia_gate` | Compute DPIA gate decision from inventory, risks, and safeguards. |
| `render_dpia_signoff` | Render a Markdown DPIA sign-off document. |

## CLI Usage / 命令行用法

```bash
python -m src.privacy_dpia_skill --list-tools
python -m src.privacy_dpia_skill --tool score_risk_matrix --args '{"risks": [{"title": "Data leak", "likelihood": 3, "impact": 5}]}'
```

## Python API Example / Python 调用示例

```python
from src.privacy_dpia_skill import handle_tool

out = handle_tool("verify_safeguards", {"highest_sensitivity": "pii", "safeguards": {"encryption_in_transit": True, "encryption_at_rest": True}})
print(out["ok"], out["result"]["coverage_pct"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
