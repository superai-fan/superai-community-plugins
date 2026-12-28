# Department AI Chargeback & Showback Engine / 部门级 AI 算力分账与成本报表引擎

`superai-org-chargeback-rpt` is a pure Python stdlib MCP plugin generating penny-exact department chargeback and showback statements with shared-overhead split rules, budget-variance flags, and Markdown/CSV exports.

`superai-org-chargeback-rpt` 是一个纯 Python 标准库实现的 MCP 插件，用于生成无尾差的部门级 AI 算力分账与 Showback 报表，支持共享开销分摊规则、预算偏差标记以及 Markdown/CSV 账务导出。

## Tools / 工具列表

1. **`compute_chargeback_statement`** — Aggregate direct department spend, allocate shared overhead via `proportional`, `headcount`, or `even` rules, and reconcile to exact cents.
   - 汇总部门直接支出并按直接消费比例、人数或均分规则分摊共享开销（精确到分，无尾差）。
2. **`evaluate_budget_variances`** — Compare each department's total chargeback against its monthly budget and flag `under`, `watch`, or `over` status.
   - 对比各部门分账总额与月度预算，标记正常、预警与超支状态。
3. **`render_markdown_ledger`** — Format a chargeback statement and budget variance table into a clean executive Markdown report.
   - 将分账报表与预算偏差渲染为可读的高管级 Markdown 报表。
4. **`export_csv_ledger`** — Export department chargeback lines as RFC 4180 CSV suitable for finance ERP import.
   - 导出符合财务系统导入规范的 CSV 分账台账。

## CLI Usage / 命令行用法

```bash
python -m src.org_chargeback_rpt --list-tools

python -m src.org_chargeback_rpt --tool compute_chargeback_statement --args '{"period":"2026-12","department_spend":{"eng":600,"product":400},"shared_overhead_usd":200,"split_rule":"proportional"}'
```

## Testing / 测试

```bash
python -m pytest -q
```

## Security & Privacy / 安全与隐私

- 100% Python 3.12 stdlib, zero external dependencies, zero network access.
- All financial calculations execute locally using exact `Decimal` arithmetic.
