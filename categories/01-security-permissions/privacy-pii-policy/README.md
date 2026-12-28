# Privacy & PII Retention Auditor / 隐私数据与保留策略审计器

Pure-Python 3.12 stdlib offline GDPR/CCPA data-inventory, retention-schedule, cross-border transfer, and DSR SLA auditor.
纯 Python 3.12 标准库离线 GDPR/CCPA 数据清单、保留期限、跨境传输与 DSR 响应 SLA 审计插件。

- Homepage: <https://superai.fan/plugins/privacy-pii-policy>
- License: MIT

## Features / 核心功能

- **Data Inventory Compliance**: Checks dataset field classifications (`public`/`internal`/`personal`/`sensitive`), GDPR Article 6 lawful bases, special-category Article 9 safeguards, encryption, and data minimization.
  **数据清单合规审计**：核验字段分级、合法性基础、敏感信息保护措施、加密与最小化原则。
- **Retention Schedule Check**: Flags indefinite or excessive retention windows versus dataset purpose ceilings and missing automated purge policies.
  **保留期限核查**：识别无限期或超期保存及缺少自动清理策略的数据集。
- **Cross-Border Transfer Review**: Validates international transfers for approved safeguards (`SCC`, `adequacy`, `BCR`) and flags missing Transfer Impact Assessments (TIA).
  **跨境传输评估**：校验跨境数据流动是否具备充分性认定、标准合同条款（SCC）与影响评估。
- **DSR SLA Tracking & Reporting**: Measures GDPR (30-day) / CCPA (45-day) Data Subject Request turnaround compliance and generates concise Markdown privacy reports.
  **DSR 响应 SLA 与报告导出**：统计主体访问/删除请求按期率并输出 Markdown 审计报告。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `audit_data_inventory` | Audit datasets for classification, lawful basis, minimization, and encryption. |
| `check_retention_schedule` | Validate retention windows and purge automation across datasets. |
| `evaluate_dsr_sla` | Evaluate DSR deletion/access request tickets against GDPR/CCPA SLA deadlines. |
| `check_cross_border_transfers` | Audit cross-border transfer flows for SCC/adequacy/BCR safeguards. |
| `generate_privacy_report` | Run full audit and render a Markdown compliance summary report. |

## CLI Usage / 命令行用法

```bash
python -m src.privacy_pii_policy --list-tools
python -m src.privacy_pii_policy --tool evaluate_dsr_sla --args '{"requests": [{"id": "DSR-1", "framework": "gdpr", "days_elapsed": 12, "status": "completed"}]}'
```

## Python API Example / Python 调用示例

```python
from src.privacy_pii_policy import handle_tool

out = handle_tool("audit_data_inventory", {
    "datasets": [{"name": "users", "purpose": "account", "lawful_basis": "contract", "classification": "personal", "encrypted": True, "retention_days": 365, "auto_purge": True}]
})
print(out["ok"], out["result"]["verdict"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
