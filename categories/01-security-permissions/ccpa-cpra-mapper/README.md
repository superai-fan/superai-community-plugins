# CCPA/CPRA Privacy Rights & GPC Mapper / CCPA/CPRA 隐私权利与 GPC 合规映射器

Offline CCPA/CPRA privacy-rights compliance mapper built with pure Python 3.12 standard library. Evaluates Global Privacy Control (GPC) opt-out honoring, sensitive personal information (SPI) limits, notice-at-collection completeness, contractor/service-provider flowdowns, and readiness scores. Zero network calls.

基于纯 Python 3.12 标准库的离线 CCPA/CPRA 隐私权利合规映射器：评估全球隐私控制（GPC）信号响应、敏感个人信息限制、收集告知完整性、合同流转条款及就绪度评分，零网络调用。

## Features / 核心功能

- **Consumer Rights Evaluation**: Track `know`, `delete`, `correct`, `opt_out_sale_share`, `limit_spi`, and `non_discrimination` readiness.
- **GPC Signal Simulator**: Verify that incoming `Sec-GPC: 1` requests suppress sale/sharing tags, cross-context behavioral ads, and third-party trackers.
- **Notice-at-Collection Audit**: Check disclosure of categories, purposes, retention periods, and sale/share flags.
- **SPI Limitation Checker**: Flag sensitive data categories lacking purpose-limitation or opt-out controls.
- **Service-Provider Contract Audit**: Validate CPRA mandatory contract restrictions against downstream vendors.

## Tools / 工具列表

| Tool | Description (EN / ZH) |
| --- | --- |
| `evaluate_gpc_handling` | Verify opt-out suppression when Sec-GPC=1 is sent / 核验 GPC=1 退出信号响应行为 |
| `audit_notice_at_collection` | Audit Notice at Collection fields and retention info / 审计收集告知必填字段 |
| `check_spi_controls` | Audit sensitive personal information safeguards / 核验敏感个人信息限制措施 |
| `audit_vendor_contracts` | Validate CPRA service-provider contract clauses / 审计供应商合同必备限制条款 |
| `score_cpra_readiness` | Compute weighted 0-100 CCPA/CPRA readiness score / 计算加权 CCPA/CPRA 就绪度评分 |

## CLI Usage / 命令行用法

```bash
python -m src.ccpa_cpra_mapper --list-tools
python -m src.ccpa_cpra_mapper --tool evaluate_gpc_handling --args '{"sec_gpc":"1","tags_fired":["analytics"],"sale_share_enabled":false,"user_acknowledged":true}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

res = handle_tool(
    "score_cpra_readiness",
    {
        "controls": {
            "notice_at_collection": True,
            "gpc_honored": True,
            "opt_out_link": True,
            "spi_limit_link": True,
            "dsr_workflow": True,
            "vendor_addenda": True,
            "retention_schedule": True,
            "annual_risk_assessment": False,
        }
    },
)
print(res["ok"], res["result"]["score"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
