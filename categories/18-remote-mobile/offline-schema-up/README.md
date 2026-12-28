# offline-schema-up

**Offline Client Schema Migration Planner** / **离线客户端本地库版本迁移与回滚规划器**

Pure Python 3.12 stdlib plugin (`superai-offline-schema-up`, category `远程与移动端`, mode `hybrid`) for planning shortest-path multi-step schema upgrades, auditing rollback coverage, simulating record migrations, and generating Markdown runbooks.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `plan_migration_path` | Compute shortest migration sequence between `from_version` and `to_version` via BFS. | 通过 BFS 计算起止版本间的最短迁移步骤序列。 |
| `audit_migration_graph` | Detect missing rollbacks, destructive field drops, unreachable versions, and duplicate edges. | 检测缺少回滚、破坏性删字段、不可达版本与重复迁移边。 |
| `simulate_record_migration` | Dry-run declarative field ops (`add_field`, `rename_field`, `drop_field`, `cast_type`) on JSON records. | 在样例 JSON 记录上演练字段增改删与类型转换迁移。 |
| `render_migration_runbook_md` | Generate a Markdown upgrade/rollback checklist and risk summary. | 生成 Markdown 升级与回滚演练执行清单。 |

## CLI Usage / 命令行用法

```bash
python -m src.offline_schema_up --list-tools
python -m src.offline_schema_up --tool plan_migration_path --args '{"from_version": 1, "to_version": 3, "migrations": [{"from": 1, "to": 2, "ops": []}, {"from": 2, "to": 3, "ops": []}]}'
```

## Testing / 测试

```bash
python -m pytest -q
```
