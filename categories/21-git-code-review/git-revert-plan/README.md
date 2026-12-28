# Safe Multi-Commit Revert & Rollback Planner (`git-revert-plan`)

多提交安全回滚与依赖次序规划器 — Pure Python stdlib MCP plugin for ordering multi-commit rollbacks in reverse topological order, flagging downstream dependent commits touching overlapping files, detecting merge/migration hazards, and emitting rollback checklists.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `plan_revert_sequence` | Order target commits newest-first respecting DAG parentage and merge flags (`-m 1`). | 按提交 DAG 拓扑逆序排列目标回滚提交，并标记合并提交参数。 |
| `detect_downstream_conflicts` | Identify non-reverted later commits that touch the same files as target reverts. | 识别未包含在回滚列表内但修改了重叠文件的后续依赖提交。 |
| `audit_revert_hazards` | Flag irreversible schema migrations, auth/security edits, and squash/merge commits. | 标记不可逆数据库迁移、安全敏感变更与合并提交风险。 |
| `build_rollback_checklist` | Generate a complete Markdown rollback runbook with commands and verification gates. | 生成含回滚命令序列、风险提醒与验证门禁的 Markdown 检查清单。 |

## CLI Usage / 命令行用法

```bash
python -m src.git_revert_plan --list-tools
python -m src.git_revert_plan --tool plan_revert_sequence --args '{"commits":[{"sha":"c1","files":["a.py"]},{"sha":"c2","parents":["c1"],"files":["b.py"]}],"target_shas":["c1","c2"]}'
```

## Testing / 运行测试

```bash
python -m pytest -q
```

## Zero-Trust Notes / 零信任说明

- Pure Python 3.12 standard library only (`argparse`, `json`, `typing`).
- Pure planning over caller-supplied commit metadata; zero git subprocess or network access.
