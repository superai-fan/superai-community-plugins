# Unallocated Cloud Spend & Tag Coverage (`finops-alloc-qa`)

Bilingual FinOps governance auditor evaluating billing line-item exports for required allocation tags (`owner`, `cost_center`, `env`, `service`), computing dollar-weighted vs count-weighted coverage, maturity grades, and prioritized remediation lists.

未分摊云支出比例与标签覆盖率审计器：扫描云账单明细表中的必填归属标签，核算按金额加权与按条目加权的覆盖率、FinOps 成熟度评级，并输出高影响未归属服务修复清单。

## Tools / 工具列表

1. **`audit_tag_coverage`** (`审计账单标签覆盖率与成熟度`): Measures overall fully-allocated spend %, unallocated dollars, per-tag completeness, and FinOps maturity level (`crawl`, `walk`, `run`).
2. **`rank_unallocated_services`** (`排序未分摊金额最高的服务与账户`): Groups unallocated spend by service or account ID so teams tackle the biggest blind spots first.
3. **`suggest_default_allocations`** (`生成未分摊费用按权重兜底分摊方案`): Distributes unallocated shared spend across tagged cost centers proportionally by direct spend to reconcile 100% of the bill.
4. **`score_allocation_trend`** (`对比多月标签覆盖率治理趋势`): Tracks dollar-weighted allocation % across billing months showing net improvement velocity and remaining gap to target.

## CLI Usage / 命令行用法

```bash
python -m src.finops_alloc_qa --list-tools
python -m src.finops_alloc_qa --tool audit_tag_coverage --args '{"line_items":[{"id":"l1","service":"compute","cost_usd":500,"tags":{"owner":"core","env":"prod"}}],"required_tags":["owner","cost_center","env"]}'
```

## Testing / 测试

```bash
python -m pytest -q
```
