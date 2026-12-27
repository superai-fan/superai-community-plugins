# Data Mesh Governance Skill / 数据网格治理技能包

Pure-Python 3.12 stdlib data-product governance and domain-ownership auditor covering producer contracts, SLA tiers, catalog metadata, PII controls, and 6-pillar readiness scorecards.
纯 Python 3.12 标准库实现的数据产品治理与域权属评审技能包。

- Homepage: <https://superai.fan/plugins/data-mesh-skill>
- License: MIT

## Features / 核心功能

- **Data-Product Audit**: Validates producer contract, output ports, catalog metadata, lineage, and ownership across 6 Data Mesh pillars.
  **数据产品审计**：覆盖可发现、可寻址、可信、自描述、可互操作与安全六大维度。
- **SLA & PII Tier Checker**: Compares declared SLAs against `gold`/`silver`/`bronze` benchmarks and enforces PII safeguard requirements.
  **SLA 与 PII 分级校验**：按服务等级与敏感度核验目标及合规措施。
- **Domain Ownership Audit**: Detects duplicate products, missing owners, and broken cross-domain lineage across portfolios.
  **域权属与血缘检查**：发现孤立产品、重名冲突与断链血缘。
- **Readiness Scorecard**: Computes 0-100 scores (`A`-`D`) and certification verdicts (`production_ready`/`pilot`/`incubating`).
  **就绪度评分卡**：输出清晰认证等级与改进建议。
- **Markdown Export**: Renders a governance council review scorecard.
  **评分卡导出**：生成规范 Markdown 评审报告。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `audit_data_product` | Validate a data product across metadata, ports, contract, and catalog. |
| `validate_domain_ownership` | Audit a portfolio of data products for ownership and lineage issues. |
| `check_sla_and_pii` | Check tier SLA targets and PII tier security controls. |
| `score_readiness` | Compute 6-pillar readiness score and certification verdict. |
| `render_mesh_scorecard` | Render a Markdown Data Product Readiness Scorecard. |

## CLI Usage / 命令行用法

```bash
python -m src.data_mesh_skill --list-tools
python -m src.data_mesh_skill --tool check_sla_and_pii --args '{"tier": "gold", "pii_tier": "pii", "slas": {"freshness_minutes": 30, "completeness_pct": 99.8, "availability_pct": 99.9}, "controls": {"encryption": true, "masking": true, "retention_days": 365, "access_approval": true}}'
```

## Python API Example / Python 调用示例

```python
from src.data_mesh_skill import handle_tool

out = handle_tool("audit_data_product", {"product": {"name": "orders", "domain": "commerce", "owner": "@data"}})
print(out["ok"], len(out["result"]["issues"]))
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
