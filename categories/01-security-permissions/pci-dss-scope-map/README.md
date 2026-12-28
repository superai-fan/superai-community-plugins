# PCI-DSS v4.0 CDE Segmentation & Scope Mapper / PCI-DSS v4.0 CDE 分段与范围映射器

Offline PCI-DSS v4.0 Cardholder Data Environment (CDE) segmentation, data-flow boundary, compensating control, and SAQ readiness auditor. Helps classify assets into `cde`, `connected_to`, `security_impacting`, or `out_of_scope` zones via graph reachability. Pure Python 3.12 stdlib, zero network calls.

离线 PCI-DSS v4.0 持卡人数据环境（CDE）分段、数据流边界、补偿性控制与 SAQ 就绪度审计器：通过图可达性将资产分类为 `cde`/`connected_to`/`security_impacting`/`out_of_scope`。纯 Python 3.12 标准库实现，零网络调用。

## Features / 核心功能

- **Scope Classification**: Classify every asset into `cde`, `connected_to`, `security_impacting`, or `out_of_scope` using declared flows and tokenization boundaries.
- **Segmentation Leak Audit**: Flag unencrypted, unsegmented, or undocumented paths bridging out-of-scope networks directly into the CDE.
- **Compensating Control Validator**: Verify compensating controls declare constraint, objective, implementation, risk coverage, and maintenance plan.
- **SAQ Readiness Score**: Estimate eligibility (`SAQ-A`, `SAQ-A-EP`, `SAQ-D`) and readiness score against core v4.0 control signals.
- **Scope-Reduction Plan**: Highlight the smallest flow/tokenization changes that shrink in-scope asset count the most.

## Tools / 工具列表

| Tool | Description (EN / ZH) |
| --- | --- |
| `classify_cde_scope` | Classify assets into PCI-DSS scope zones via flow graph / 基于流图判定资产 PCI 范围分类 |
| `audit_segmentation_flows` | Flag unsegmented or plaintext flows into CDE / 审计进入 CDE 的分段与加密风险流 |
| `validate_compensating_control` | Validate PCI v4.0 compensating control completeness / 校验补偿性控制声明完整性 |
| `assess_saq_readiness` | Estimate SAQ type eligibility and readiness score / 评估 SAQ 适用类型与就绪度评分 |
| `suggest_scope_reduction` | Identify top boundary cuts reducing in-scope assets / 给出缩小合规范围的关键切断点 |

## CLI Usage / 命令行用法

```bash
python -m src.pci_dss_scope_map --list-tools
python -m src.pci_dss_scope_map --tool classify_cde_scope --args '{"assets":[{"id":"pay-db","stores_chd":true},{"id":"web","stores_chd":false}],"flows":[{"source":"web","target":"pay-db","encrypted":true}]}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

res = handle_tool(
    "assess_saq_readiness",
    {
        "stores_chd": False,
        "uses_redirect_iframe_only": True,
        "controls": {"tls_1_2_plus": True, "mfa_admin": True, "quarterly_asv_scan": True, "waf_enabled": True},
    },
)
print(res["ok"], res["result"]["recommended_saq"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
