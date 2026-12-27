---
name: cloud-finops-skill
description: Cloud FinOps cost-optimization review skill: audit rightsizing, idle assets, egress, storage tiering, commitment coverage, and tagging hygiene; calculate projected savings and render executive FinOps memos. / 云成本 FinOps 优化评审技能包。
---

# Cloud FinOps Review Skill / 云成本 FinOps 评审技能包

Use this skill during monthly cloud-cost reviews, architecture cost gates, or annual commitment-coverage planning.
在月度云成本治理评审、架构降本检查或年度承诺覆盖率规划时使用本技能。

## Six FinOps Levers / 六大优化抓手

1. **Rightsizing**: Shrink consistently over-provisioned compute (`avg_cpu_pct < 20%`).
2. **Idle Assets**: Terminate unattached volumes, unused balancers, and zero-traffic instances.
3. **Egress Control**: Minimize cross-region/public egress with caching, compression, or VPC endpoints.
4. **Storage Tiering**: Move cold, infrequently accessed data to archive/infrequent tiers.
5. **Commitment Coverage**: Cover steady-state baseline spend with savings plans or reserved capacity.
6. **Tagging Hygiene**: Enforce `owner`, `service`, and `cost_center` tags for accurate showback/chargeback.

## Recommended Workflow / 推荐工作流

1. **Audit Resources (`audit_finops_resources`)**: Flag idle, over-provisioned, high-egress, and untiered storage items with estimated monthly waste.
2. **Check Tagging Hygiene (`check_tagging_hygiene`)**: Score required tag coverage (0-100, Grade `A`-`D`) and list untagged cost centers.
3. **Calculate Savings (`calculate_savings_plan`)**: Project monthly/annual savings across optimization levers and commitment coverage targets.
4. **Build Checklist (`build_finops_checklist`)**: Generate a six-lever FinOps review checklist.
5. **Emit Executive Memo (`render_finops_memo`)**: Render a crisp Markdown memo summarizing waste, savings, and priority actions.

## Example / 示例

```python
from src.cloud_finops_skill import handle_tool

out = handle_tool(
    "audit_finops_resources",
    {
        "resources": [
            {"id": "web-01", "type": "compute", "monthly_cost": 400, "avg_cpu_pct": 12, "tags": {"owner": "@web"}},
            {"id": "vol-9", "type": "storage", "monthly_cost": 120, "idle": True, "tags": {}},
        ]
    },
)
print(out["result"]["total_estimated_monthly_savings"])
```
