# SQL Row-Level Security Auditor (`sql-rls-auditor`)

Offline PostgreSQL-style Row-Level Security (`RLS`) linter and hardened policy generator, zero network calls, zero third-party dependencies.

离线 PostgreSQL 风格行级安全（`RLS`）策略审计与加固生成工具，零网络调用，零第三方依赖。

## Features / 功能特性

- **RLS001 Table Missing `ENABLE ROW LEVEL SECURITY`**: Flags tables containing tenant columns (e.g. `tenant_id`, `org_id`) lacking `ENABLE ROW LEVEL SECURITY`.
- **RLS002 RLS Enabled With Zero Policies**: Flags tables where RLS is enabled but no `CREATE POLICY` statements exist (default-deny surprises or broken ops).
- **RLS003 Overly Permissive `USING (true)` / `WITH CHECK (true)`**: Flags policies that bypass isolation completely.
- **RLS004 Policy Missing `WITH CHECK` on Write**: Flags `FOR ALL` / `FOR INSERT` / `FOR UPDATE` policies lacking a `WITH CHECK` write guard.
- **RLS005 Missing Tenant Context Predicate**: Checks whether policy predicates reference a configured tenant column or `current_setting(...)`.
- **RLS006 `TO PUBLIC` Policy Scope**: Warns when a policy targets `PUBLIC` instead of scoped application roles.
- **RLS007 Missing `FORCE ROW LEVEL SECURITY`**: Advises forcing RLS on sensitive multi-tenant tables to cover table owners.

## Tools / 工具列表

| Tool | Description / 说明 |
|------|--------------------|
| `audit_rls_policies` | Audit SQL DDL for RLS001–RLS007 multi-tenant isolation risks and return score. |
| `extract_rls_inventory` | List every table's RLS enabled/forced state and attached `CREATE POLICY` metadata. |
| `check_role_coverage` | Verify which SQL command scopes (`SELECT`/`INSERT`/`UPDATE`/`DELETE`) are covered per table. |
| `generate_hardened_policies` | Emit `ENABLE`/`FORCE ROW LEVEL SECURITY` and scoped tenant-isolation policy SQL. |
| `summarize_tenant_risk` | Rank tables by cross-tenant exposure risk tier. |

## CLI Usage / 命令行用法

```bash
python -m src.sql_rls_auditor --list-tools
python -m src.sql_rls_auditor --tool audit_rls_policies --args '{"sql": "CREATE TABLE docs (id BIGINT, tenant_id BIGINT); ALTER TABLE docs ENABLE ROW LEVEL SECURITY; CREATE POLICY p_all ON docs FOR ALL USING (true);"}'
```

## Python API Example / Python API 示例

```python
from src import PLUGIN_ID, handle_tool

ddl = """
CREATE TABLE notes (id BIGINT, tenant_id BIGINT, body TEXT);
ALTER TABLE notes ENABLE ROW LEVEL SECURITY;
CREATE POLICY p_open ON notes FOR SELECT TO PUBLIC USING (true);
"""

res = handle_tool("audit_rls_policies", {"sql": ddl})
assert res["ok"] is True
print(PLUGIN_ID, res["result"]["score"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
