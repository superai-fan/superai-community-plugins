# Incident Paging Load & Burnout Simulator (`superai-escalation-sim-lab`)

Pure Python 3.12 standard-library simulator for sustainable on-call operations. Analyzes paging distributions across shifts, flags quiet-hour violations, runs deterministic escalation-chain Monte Carlo simulations, and scores responder burnout risk with rotation tuning recommendations.

基于 Python 3.12 纯标准库的值班告警负载与疲劳度模拟器，支持轮班告警分布分析、夜间静默时段违例统计、升级链响应时延仿真以及疲劳度风险评分。

## MCP Tools / 工具清单

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `analyze_paging_load` | Analyze paging counts, quiet-hour violations, weekend share, and fairness Gini | 统计告警分布、静默时段违例、周末占比与负载基尼系数 |
| `simulate_escalation_chain` | Simulate multi-tier escalation acknowledgement latency and drop rates | 蒙特卡洛仿真多级升级链的确认时延、升级率与漏接率 |
| `score_burnout_risk` | Compute per-responder and team on-call burnout risk scores (0–100) | 计算个人与团队值班疲劳度风险评分及健康分级 |
| `recommend_rotation_adjustments` | Produce concrete staffing, follow-the-sun, and noise-reduction actions | 输出轮班扩容、跨时区交接与降噪策略调整建议 |

## CLI Usage / 命令行用法

```bash
python -m src.escalation_sim_lab --list-tools

python -m src.escalation_sim_lab --tool simulate_escalation_chain --args '{"tiers":[{"name":"primary","timeout_minutes":5,"ack_probability":0.8},{"name":"secondary","timeout_minutes":10,"ack_probability":0.9}],"iterations":500,"seed":42}'
```

## License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
