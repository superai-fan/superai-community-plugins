---
name: vendor-eval-skill
description: Bilingual build-vs-buy and SaaS vendor evaluation skill with weighted RFP scoring matrix, security/compliance gates, 3-year TCO calculator, and executive decision memo generator.
---

# Vendor Evaluation & Build-vs-Buy Skill / 供应商评估与自建采购决策技能包

## When to Use / 适用场景
- Selecting between SaaS vendors during an RFP or renewal cycle.
- Evaluating whether to build internally versus buy a commercial platform.
- 在 SaaS 选型、续约谈判或“自建 vs 采购”评审时，产出可审计的量化对比与高管决策备忘录。

## Workflow / 标准评估流程
1. **Define Weighted Criteria / 定义权重标准**: Agree on functional, integration, reliability, security, support, and commercial weights summing to 1.0 (or auto-normalized).
2. **Score RFP Matrix / 计算加权 RFP 矩阵**: Call `score_rfp_matrix` to rank candidates, detect score ties, and highlight strongest/weakest criteria per vendor.
3. **Apply Compliance Gates / 核验安全合规门禁**: Call `check_compliance_gates` to enforce mandatory controls (SOC 2, SSO/SAML, encryption at rest, data residency, DPA, exportability).
4. **Model 3-Year TCO / 测算三年 TCO**: Call `calculate_3yr_tco` for subscription, onboarding, migration, seat growth, support add-ons, and internal ops staffing.
5. **Compare Build vs Buy / 对比自建与采购**: Call `compare_build_vs_buy` to weigh engineering build effort, opportunity cost, maintenance load, and break-even horizon.
6. **Generate Decision Memo / 输出决策备忘录**: Call `render_decision_memo` to produce a Markdown memo combining rankings, gate status, TCO, and next steps.

## Review Rubric / 评估检查表
- [ ] **Normalized weights**: Criteria weights explicitly approved by product, engineering, security, and finance stakeholders.
- [ ] **Hard security gates separated from scores**: High feature score cannot override a missing SOC 2, DPA, or encryption-at-rest requirement.
- [ ] **Total cost, not sticker price**: 3-year TCO captures implementation, integration, annual uplifts, training, and ongoing admin hours.
- [ ] **Exit & lock-in plan**: Data export format and contract termination notice terms documented before signing.
- [ ] **Sensitivity checked**: Recommendation remains clear even with +/- 10% seat growth or delayed delivery.

## Example / 调用示例
```json
{
  "tool": "calculate_3yr_tco",
  "args": {
    "option_name": "Acme SaaS",
    "annual_license": 48000,
    "annual_uplift_pct": 5.0,
    "implementation_cost": 18000,
    "migration_cost": 7000,
    "annual_ops_cost": 12000,
    "annual_support_addon": 4000
  }
}
```
