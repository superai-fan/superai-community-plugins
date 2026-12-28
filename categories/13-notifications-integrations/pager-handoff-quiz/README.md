# On-Call Readiness & Incident Drill Scorer (`superai-pager-handoff-quiz`)

Pure Python 3.12 standard-library readiness quiz and tabletop evaluator for engineering on-call onboarding. Provides reproducible incident scenarios, grades triage/escalation/runbook/mitigation answers, checks contact recall, and builds team readiness scorecards using RFC 2606 links only.

基于 Python 3.12 纯标准库的值班上岗演练与应急响应评测器，支持可复现故障场景生成、分级/升级/手册/止血多维评分、联系人回忆核验及团队就绪度看板生成。

## MCP Tools / 工具清单

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `generate_drill_scenario` | Fetch an incident drill prompt with symptoms, severity rubric, and RFC 2606 runbook | 获取包含故障症状、分级标准与 RFC 2606 手册地址的演练题 |
| `score_drill_submission` | Grade a responder's drill submission across triage, escalation, runbook, and mitigation | 按分级、升级、手册与止血四维度评分单次值班演练作答 |
| `verify_contact_recall` | Check recalled escalation owners and runbooks against the team directory | 核对值班人回忆的升级联系人与手册是否与目录一致 |
| `build_readiness_scorecard` | Aggregate multiple drill results into a team readiness scorecard and training plan | 汇总多人演练结果并输出团队就绪度评分卡与补训建议 |

## CLI Usage / 命令行用法

```bash
python -m src.pager_handoff_quiz --list-tools

python -m src.pager_handoff_quiz --tool generate_drill_scenario --args '{"scenario_id":"db_pool_exhaustion"}'
```

## License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
