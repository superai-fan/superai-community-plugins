# Prepaid Grant & Commitment Burn Projector / 预付代金券与承诺额度消耗预测器

`superai-credit-burn-alert` is a pure Python stdlib MCP plugin for tracking prepaid cloud/AI credits and commitment grants: projecting exhaustion dates under linear, exponential, and seasonal burn models, and flagging both early exhaustion and expiring unused credit waste.

`superai-credit-burn-alert` 是一个纯 Python 标准库实现的 MCP 插件，用于跟踪预付额度与承诺代金券消耗进度：支持线性、指数与季节性模型预测耗尽日期，预警提前耗尽或过期浪费。

## Tools / 工具列表

1. **`project_credit_runway`** — Simulate remaining balance day-by-day under `linear`, `exponential`, or `seasonal` burn curves, reporting exhaustion date and unused balance at expiry.
   - 按线性、指数或季节模型逐日推演剩余余额，输出耗尽日期与到期浪费额。
2. **`audit_grant_portfolio`** — Evaluate multiple prepaid grants/credits together against expiry dates, classifying `early_exhaustion`, `expiring_waste`, `on_track`, and `exhausted`.
   - 批量审计多笔预付额度与代金券的到期风险与消耗状态。
3. **`calculate_optimal_burn_pace`** — Compute the target daily burn rate required to exhaust a grant right before expiry without under-utilizing or overshooting early.
   - 反推刚好在到期前用完额度的目标日消耗速率与调整建议。
4. **`generate_burn_alerts`** — Emit prioritized action alerts across a credit portfolio with severity levels and recommended top-up or workload-shift actions.
   - 生成按严重程度排序的预警清单及充值/迁移建议。

## CLI Usage / 命令行用法

```bash
python -m src.credit_burn_alert --list-tools

python -m src.credit_burn_alert --tool project_credit_runway --args '{"remaining_usd":3000,"daily_burn_usd":120,"days_until_expiry":20,"model":"linear"}'
```

## Testing / 测试

```bash
python -m pytest -q
```

## Security & Privacy / 安全与隐私

- 100% Python 3.12 stdlib, zero external dependencies, zero network access.
- Executes locally on caller-provided grant balances and burn assumptions.
