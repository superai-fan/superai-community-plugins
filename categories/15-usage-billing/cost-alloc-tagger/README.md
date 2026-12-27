# FinOps Cost-Center Allocation & Tag Auditor / FinOps 成本中心分摊与标签审计器

`superai-cost-alloc-tagger` is a pure Python stdlib MCP plugin for FinOps tag governance and chargeback/showback allocation: auditing missing `team`/`env`/`project` tags, validating allowed taxonomies, and proportionally allocating shared infrastructure costs across cost centers with penny-exact rounding.

`superai-cost-alloc-tagger` 是一个纯 Python 标准库实现的 MCP 插件，用于 FinOps 标签治理与费用分摊：审计缺失的 `team`/`env`/`project` 标签、校验允许值字典，并将共享基础设施费用精确分摊至各成本中心。

## Tools / 工具列表

1. **`audit_tag_compliance`** — Check usage records for missing required tags, blank values, and invalid taxonomy entries, reporting tagged-spend coverage percentage and non-compliant spend.
   - 扫描用量记录中的缺失标签、空值及非法枚举值，输出已标注消费覆盖率与不合规金额。
2. **`allocate_shared_costs`** — Split shared platform/GPU/networking pools across cost centers using `proportional_direct`, `even`, or `custom_weights` strategies with exact cent reconciliation.
   - 支持按直接消费比例、均分或自定义权重将共享资源池精确分摊至各成本中心（无尾差）。
3. **`suggest_tag_backfill`** — Apply regex/keyword mapping rules on resource or service names to suggest missing `team`/`env`/`project` tags for untagged records.
   - 根据资源名或服务名的规则映射为无标签记录生成回填建议。
4. **`generate_showback_report`** — Combine tag compliance, shared-cost allocation, and per-team/environment breakdowns into a single executive FinOps showback summary.
   - 生成包含合规率、共享分摊与部门/环境维度的综合 Showback 报表。

## CLI Usage / 命令行用法

```bash
python -m src.cost_alloc_tagger --list-tools

python -m src.cost_alloc_tagger --tool audit_tag_compliance --args '{"records":[{"resource":"api-gw","cost_usd":100,"tags":{"team":"core","env":"prod","project":"chat"}}]}'
```

## Testing / 测试

```bash
python -m pytest -q
```

## Security & Privacy / 安全与隐私

- 100% Python 3.12 stdlib, zero external dependencies, zero network access.
- Executes locally on caller-supplied billing and tag JSON records.
