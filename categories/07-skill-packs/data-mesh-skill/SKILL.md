---
name: data-mesh-skill
description: Data-product governance and domain-ownership design skill: validate producer contracts, freshness/completeness SLAs, catalog metadata, PII tiers, cross-domain lineage, and readiness scorecards. / 数据产品治理与域权属设计技能包。
---

# Data Mesh Governance Skill / 数据网格治理技能包

Use this skill when designing, reviewing, or certifying domain-owned **data products** inside a federated **Data Mesh** architecture.
在设计、评审或认证联邦式**数据网格（Data Mesh）**中的域级**数据产品（Data Product）**时使用本技能。

## Six Data-Product Pillars / 六大核心原则

1. **Discoverable / 可发现**: Rich catalog description, domain tag, glossary terms, and searchable ownership.
2. **Addressable / 可寻址**: Versioned stable output ports with explicit format (`parquet`, `table`, `event_stream`, `api`).
3. **Trustworthy / 可信**: Declared freshness, completeness, and availability SLAs matched to tier (`gold`/`silver`/`bronze`).
4. **Self-Describing / 自描述**: Linked producer contract specifying schema fields, types, and breaking-change versioning.
5. **Interoperable / 可互操作**: Global canonical keys and documented upstream lineage sources.
6. **Secure / 安全合规**: Explicit PII classification (`public`/`internal`/`pii`/`sensitive_pii`) with matching encryption, masking, and retention controls.

## Recommended Workflow / 推荐工作流

1. **Audit Data Product (`audit_data_product`)**: Validate all metadata, ports, contract, SLA, catalog, and security controls.
2. **Check SLA & PII Tiers (`check_sla_and_pii`)**: Ensure tier SLA targets (`gold`/`silver`/`bronze`) and PII safeguards are met.
3. **Validate Domain Ownership (`validate_domain_ownership`)**: Detect duplicate product IDs, missing stewards, and broken upstream lineage across domains.
4. **Score Readiness (`score_readiness`)**: Compute the 6-pillar scorecard (0-100, Grade `A`-`D`, `production_ready`/`pilot`/`incubating`).
5. **Render Scorecard (`render_mesh_scorecard`)**: Emit a crisp Markdown governance scorecard ready for domain council review.

## Example / 示例

```python
from src.data_mesh_skill import handle_tool

out = handle_tool(
    "score_readiness",
    {
        "product": {
            "name": "orders_curated",
            "domain": "commerce",
            "owner": "@commerce-data",
            "tier": "gold",
            "pii_tier": "pii",
            "producer_contract": {"version": "1.0.0", "schema_url": "https://example.com/contracts/orders"},
            "ports": [{"name": "warehouse", "format": "table", "version": "v1"}],
            "slas": {"freshness_minutes": 30, "completeness_pct": 99.8, "availability_pct": 99.9},
            "catalog": {"description": "Curated commerce order facts", "tags": ["orders", "revenue"], "glossary_terms": ["GMV"], "lineage_sources": ["raw_orders"]},
            "controls": {"encryption": True, "masking": True, "retention_days": 365, "access_approval": True},
        }
    },
)
print(out["result"]["verdict"], out["result"]["overall_score"])
```
