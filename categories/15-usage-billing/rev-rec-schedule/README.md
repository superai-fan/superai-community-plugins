# Annual SaaS Deferred Revenue Schedule Gen / 年付订阅递延收入与月度确认排期表

`superai-rev-rec-schedule` is a pure Python stdlib MCP plugin generating penny-exact straight-line (ASC-606-style) revenue recognition and deferred-revenue amortization schedules for annual SaaS contracts, including mid-month starts, upgrades, and cancellations.

`superai-rev-rec-schedule` 是一个纯 Python 标准库实现的 MCP 插件，用于生成无尾差的直线法收入确认与递延收入摊销排期表，支持月中起算、合同升级追加与退订终止。

## Tools / 工具列表

1. **`build_contract_schedule`** — Generate a monthly recognition and ending deferred-revenue schedule for a single contract (day-prorated or equal-month straight-line).
   - 生成单份合同按日折算或等月直线法摊销排期表（精确到分）。
2. **`consolidate_portfolio_schedule`** — Roll up multiple SaaS contracts (including optional mid-term upgrades or cancellation dates) into a unified monthly recognized & deferred revenue ledger.
   - 汇总多份合同（含升级与退订）输出合并月度确认收入与递延余额表。
3. **`apply_contract_cancellation`** — Compute earned revenue through cancellation date, remaining unearned refund/credit, and post-cancel deferred balance adjustment.
   - 计算退订截止日的已确认收入、未赚取退款额及递延余额冲销。
4. **`verify_schedule_reconciliation`** — Assert that total recognized revenue plus ending deferred revenue equals invoiced contract value within exact cents.
   - 校验“累计确认收入 + 期末递延余额 = 合同开票总额”会计恒等式。

## CLI Usage / 命令行用法

```bash
python -m src.rev_rec_schedule --list-tools

python -m src.rev_rec_schedule --tool build_contract_schedule --args '{"contract_id":"C-100","total_value_usd":12000,"start_date":"2026-01-01","term_months":12}'
```

## Testing / 测试

```bash
python -m pytest -q
```

## Security & Privacy / 安全与隐私

- 100% Python 3.12 stdlib, zero external dependencies, zero network access.
- Executes locally with exact `Decimal` arithmetic (informational schedule helper; confirm accounting treatment with a qualified CPA).
