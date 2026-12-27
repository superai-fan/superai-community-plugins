# DR Failover Runbook Skill / 容灾切换演练技能包

Pure-Python 3.12 stdlib Disaster Recovery (DR) RTO/RPO auditor, backup-cadence checker, split-brain/DNS readiness validator, and failover-drill scorecard builder.
纯 Python 3.12 标准库实现的灾难恢复（DR）RTO/RPO 与切换演练技能包。

- Homepage: <https://superai.fan/plugins/dr-failover-skill>
- License: MIT

## Features / 核心功能

- **DR Plan Validation**: Checks RTO/RPO declarations, backup cadence, restore-test freshness, DNS TTL, split-brain fencing, ownership, and failback steps.
  **容灾预案校验**：检查目标、防脑裂、DNS TTL 与回切预案完整性。
- **Backup Cadence Audit**: Compares snapshot intervals against RPO and verifies cross-region, encrypted, and immutable copies.
  **备份频率与完整性审计**：核验异地副本、加密与不可变性。
- **RTO/RPO Drill Checker**: Compares achieved recovery times and data-loss windows against targets.
  **RTO/RPO 达标核验**：输出实测与目标差值及是否通过。
- **Post-Drill Gap Scoring**: Produces a 0-100 DR readiness score (`A`-`D`) and verdict.
  **演练缺口评分**：量化容灾成熟度与整改项。
- **Markdown Runbook Export**: Renders a clean DR runbook and drill scorecard.
  **容灾手册导出**：输出规范 Markdown 文档。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `audit_dr_plan` | Validate DR plan readiness, DNS TTL, split-brain guards, and ownership. |
| `check_rto_rpo` | Compare achieved RTO/RPO drill metrics against target limits. |
| `audit_backup_cadence` | Audit backup interval, restore testing, encryption, and immutability. |
| `score_dr_drill` | Score overall DR readiness from plan, backup, and drill metrics. |
| `render_dr_runbook` | Render a Markdown DR RTO/RPO runbook and scorecard. |

## CLI Usage / 命令行用法

```bash
python -m src.dr_failover_skill --list-tools
python -m src.dr_failover_skill --tool check_rto_rpo --args '{"target_rto_minutes": 30, "actual_rto_minutes": 25, "target_rpo_minutes": 15, "actual_rpo_minutes": 8}'
```

## Python API Example / Python 调用示例

```python
from src.dr_failover_skill import handle_tool

out = handle_tool("audit_backup_cadence", {"rpo_minutes": 15, "backup_interval_minutes": 10, "cross_region": True, "encrypted": True, "immutable": True, "last_restore_test_days_ago": 20})
print(out["ok"], out["result"]["score"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
