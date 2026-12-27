---
name: data-contract-kit
description: Data contract authoring and evolution skill for defining producer/consumer schemas, freshness/completeness/uniqueness SLOs, validating breaking schema changes, scoring contract maturity, and rendering YAML/Markdown specs. / 数据契约编写与演进技能包，支持 Schema 与 SLO 定义、破坏性变更检测、成熟度评分与 YAML/Markdown 规范渲染。
---

# Data Contract Skill Kit / 数据契约技能包

Use this skill when establishing agreements between data producers and downstream consumers for datasets, tables, or event streams.
当为数据表、数仓数据集或事件流建立生产方与消费方契约时使用本技能。

## Core Pillars / 核心支柱

1. **Clear Ownership / 权责清晰**: Every contract names one producer team, an owner handle, and explicit downstream consumers.
2. **Typed & Documented Schema / 类型与语义明确**: Declare field types, `required` flags, uniqueness keys, descriptions, and PII classifications.
3. **Measurable Quality SLOs / 可量化质量目标**: Specify `freshness_minutes`, `completeness_pct`, `uniqueness_key`, and `retention_days`.
4. **Safe Schema Evolution / 安全演进**: Additive optional fields are `minor`; removals, type narrowing, or making fields required are breaking (`major`) changes.

## Recommended Workflow / 推荐工作流

1. **Author Contract (`create_contract`)**: Generate a normalized contract spec with YAML and Markdown outputs.
2. **Validate Contract (`validate_contract`)**: Verify SemVer, types, uniqueness keys, PII declarations, and SLO ranges.
3. **Check Evolution Safety (`diff_schema_evolution`)**: Compare `v1` vs `v2` schemas to catch breaking changes and determine the required SemVer bump (`major`/`minor`/`patch`/`none`).
4. **Score Maturity (`score_maturity`)**: Assess Level 1-4 maturity across ownership, schema rigor, SLOs, governance, and consumer tracking.
5. **Publish Spec (`render_contract_spec`)**: Emit a shareable Markdown + YAML contract document for pull-request review.

## Quality Checklist / 评审清单

- [ ] Contract name, SemVer version, producer owner, and at least one consumer declared.
- [ ] Every column has a valid canonical type, description, and explicit `required` boolean.
- [ ] At least one uniqueness/primary key exists in the schema.
- [ ] PII fields are tagged (`pii: true`) with retention period specified.
- [ ] Freshness (`freshness_minutes`) and completeness (`completeness_pct`) SLOs are defined.
- [ ] Breaking changes bump major version and coordinate consumer migration windows.

## Example / 示例

```python
from src.data_contract_kit import handle_tool

spec = handle_tool(
    "create_contract",
    {
        "name": "orders_daily",
        "version": "1.0.0",
        "owner": "@commerce-data",
        "consumers": ["@analytics", "@finance"],
        "fields": [
            {"name": "order_id", "type": "string", "required": True, "unique": True, "description": "Order identifier"},
            {"name": "total_cents", "type": "integer", "required": True, "description": "Gross order amount"},
        ],
        "slos": {"freshness_minutes": 60, "completeness_pct": 99.5, "retention_days": 365},
    },
)
print(spec["ok"])
```

## Anti-Patterns to Avoid / 应避免的反模式

- Silently dropping or renaming columns used by downstream BI or ML pipelines.
- Publishing datasets with no freshness or completeness expectations.
- Leaving PII columns untagged without retention limits.
