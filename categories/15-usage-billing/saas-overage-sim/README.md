# Metered Overage, Soft-Cap & Grace Modeler (`saas-overage-sim`)

Bilingual FinOps and monetization modeler evaluating metered overage policies (`strict_overage`, `soft_cap_upgrade`, `hard_cap`, `grace_buffer`) across skewed customer usage curves.

超额计费软顶与宽限期收益模拟器：对比严格超额计费、软顶引导升档、硬顶限流与宽限期豁免四类策略的净收入、升档转化、流失折损及账单冲击风险。

## Tools / 工具列表

1. **`simulate_overage_policy`** (`模拟单一超额策略收益与冲击`): Evaluates one policy over customer usage records, computing base MRR, overage revenue, upgrade lift, waived grace dollars, churn loss, and bill-shock accounts.
2. **`compare_overage_policies`** (`横向对比四类超额与软顶策略`): Runs side-by-side comparisons of `strict_overage`, `soft_cap_upgrade`, `hard_cap`, and `grace_buffer`, picking the highest net-revenue and lowest bill-shock options.
3. **`sweep_grace_allowance`** (`扫描最优宽限期比例与豁免上限`): Sweeps candidate grace buffer percentages (e.g., 0%, 5%, 10%, 20%) showing revenue waived vs churn avoided and optimal net MRR.
4. **`flag_bill_shock_accounts`** (`识别高风险账单冲击账户`): Ranks individual customers whose projected overage exceeds a bill-shock multiple of their base plan and assigns recommended proactive outreach actions.

## CLI Usage / 命令行用法

```bash
python -m src.saas_overage_sim --list-tools
python -m src.saas_overage_sim --tool compare_overage_policies --args '{"accounts":[{"account_id":"a1","base_fee_usd":100,"included_units":1000,"actual_units":1600}],"overage_unit_price_usd":0.15}'
```

## Testing / 测试

```bash
python -m pytest -q
```
