# Multi-Team On-Call Equity & Holiday Audit (`superai-oncall-load-bal`)

Pure Python 3.12 standard-library equity auditor for multi-team on-call rotations. Computes weighted burden points (base hours, nights, weekends, holidays), measures Gini imbalance and burnout flags, and reconciles swap compensation balances.

基于 Python 3.12 纯标准库的多团队值班公平性与节假日补偿审计器，支持加权负担分值计算、基尼系数不均衡度评估、疲劳预警及调班补偿余额对账。

## MCP Tools / 工具清单

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `audit_team_equity` | Compute weighted on-call burden, Gini imbalance, and burnout flags per team | 统计各团队加权值班负担、基尼不均衡度与疲劳风险标记 |
| `reconcile_swap_ledger` | Track responder swap credits and outstanding compensation balances | 计算成员之间的调班替班积分与待补偿余额 |
| `suggest_holiday_assignments` | Recommend the lowest-burden eligible responders for upcoming holidays | 为即将到来的节假日推荐历史负担最低的候选值班人 |
| `render_equity_report` | Render a Markdown summary of cross-team equity and holiday burden | 输出跨团队值班公平性与节假日负担 Markdown 报告 |

## CLI Usage / 命令行用法

```bash
python -m src.oncall_load_bal --list-tools

python -m src.oncall_load_bal --tool audit_team_equity --args '{"shifts":[{"team":"sre","responder":"alice","hours":24,"night_hours":8,"is_weekend":true,"is_holiday":false}]}'
```

## License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
