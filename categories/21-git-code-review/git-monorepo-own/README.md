# Directory-Level Ownership & SLA Matrix (`git-monorepo-own`)

多目录代码归属与响应 SLA 矩阵器 — Pure Python stdlib MCP plugin mapping monorepo directory trees to primary team owners, review SLAs, and backup escalation owners while detecting orphaned directories, missing backups, and overloaded teams.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `resolve_directory_owners` | Map a list of repository directories or files to owners, SLAs, and backup escalation targets. | 按最长前缀匹配将仓库目录/文件映射到责任团队、SLA 与备援人。 |
| `audit_ownership_matrix` | Audit directory ownership for orphans, missing backups, and overloaded teams. | 审计归属矩阵中的孤儿目录、缺失备援与团队过载风险。 |
| `compute_team_load_summary` | Aggregate owned directory count, file count, and tightest SLA per team. | 按团队汇总负责目录数、文件数与最严格 SLA 指标。 |
| `render_ownership_matrix_md` | Render a Markdown ownership and SLA matrix table with audit highlights. | 输出带审计摘要的 Markdown 多目录归属与 SLA 矩阵表。 |

## CLI Usage / 命令行用法

```bash
python -m src.git_monorepo_own --list-tools
python -m src.git_monorepo_own --tool resolve_directory_owners --args '{"paths":["apps/web/src/a.ts"],"rules":[{"prefix":"apps/web","owner":"@frontend","sla_hours":4,"backup":"@platform"}]}'
```

## Testing / 运行测试

```bash
python -m pytest -q
```

## Zero-Trust Notes / 零信任说明

- Pure Python 3.12 standard library only (`argparse`, `json`, `typing`).
- Pure mapping and audit logic; zero filesystem, network, or subprocess access.
