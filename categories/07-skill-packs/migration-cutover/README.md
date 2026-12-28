# Migration Cutover Playbook Skill / 迁移割接手册技能包

Pure-Python 3.12 stdlib cutover playbook builder covering `blue_green`, `dual_write`, and `maintenance_window` migrations, freeze checklists, reconciliation gates, and rollback timers.
纯 Python 3.12 标准库实现的迁移割接手册与对账门禁技能包。

- Homepage: <https://superai.fan/plugins/migration-cutover>
- License: MIT

## Features / 核心功能

- **Strategy Playbooks**: Generates phased steps, rollback timers, and comms milestones for `blue_green`, `dual_write`, and `maintenance_window`.
  **多策略割接剧本**：支持蓝绿、双写与停机维护窗口三类方案。
- **Reconciliation Gate**: Verifies row-count drift and checksum parity before flipping traffic.
  **数据对账门禁**：严格比对源/目标行数与校验和。
- **Freeze Checklist Audit**: Checks code freeze, backup confirmation, bridge staffing, rollback readiness, and notifications.
  **冻结清单审计**：判定是否具备启动割接窗口条件。
- **Rollback Timer Evaluator**: Compares elapsed time against window and rollback deadline (`proceed`/`hold`/`trigger_rollback`).
  **回滚倒计时判定**：避免超时硬撑扩大故障影响。
- **Markdown Playbook Export**: Outputs a ready-to-execute cutover runbook.
  **手册导出**：生成规范 Markdown 文档。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `build_cutover_plan` | Build a phased cutover plan with steps, timers, and comms milestones. |
| `check_reconciliation_gate` | Verify source/target row counts and checksum parity. |
| `audit_freeze_checklist` | Validate pre-cutover freeze checklist items. |
| `evaluate_cutover_timers` | Evaluate elapsed minutes against rollback and window limits. |
| `render_cutover_playbook` | Render a Markdown migration cutover playbook. |

## CLI Usage / 命令行用法

```bash
python -m src.migration_cutover --list-tools
python -m src.migration_cutover --tool check_reconciliation_gate --args '{"source_rows": 1000, "target_rows": 1000}'
```

## Python API Example / Python 调用示例

```python
from src.migration_cutover import handle_tool

out = handle_tool("build_cutover_plan", {"name": "Orders DB Move", "strategy": "blue_green", "window_minutes": 60})
print(out["ok"], out["result"]["rollback_trigger_minute"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
