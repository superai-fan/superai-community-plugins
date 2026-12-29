# SQL Grant Privilege Auditor (`sql-grant-auditor`)

Offline SQL `GRANT` / `REVOKE` / `ROLE` privilege linter and least-privilege diff generator, zero network calls, zero third-party dependencies.

离线 SQL `GRANT` / `REVOKE` / `ROLE` 权限静态审计与最小权限修复工具，零网络调用，零第三方依赖。

## Features / 功能特性

- **SG001 `PUBLIC` Grants**: Flags privileges granted directly to `PUBLIC`.
- **SG002 `WITH GRANT OPTION` / `WITH ADMIN OPTION`**: Detects delegable privilege escalation paths.
- **SG003 Wildcard `ALL PRIVILEGES` / `*.*` Access**: Flags overly broad schema or global table wildcards.
- **SG004 Role Inheritance Cycles**: Detects cyclic `GRANT role_a TO role_b` chains using DFS cycle finding.
- **SG005 Over-Privileged Role Flags**: Flags `CREATE ROLE ... SUPERUSER`, `BYPASSRLS`, or `CREATEROLE` risk flags.
- **SG006 Unscoped `DELETE`/`TRUNCATE`/`DROP`**: Highlights destructive DML/DDL grants to shared or reader-named roles.
- **SG007 Orphan `REVOKE` / Conflicting Grants**: Spots `REVOKE` statements that do not match an earlier grant or redundant overlapping grants.
- **Least-Privilege Remediation Diffs**: Generates concrete `REVOKE` + scoped `GRANT` SQL statements.

## Tools / 工具列表

| Tool | Description / 说明 |
|------|--------------------|
| `audit_sql_grants` | Parse SQL privilege statements and report SG001–SG007 findings with risk score. |
| `detect_role_cycles` | Build the role inheritance graph and detect direct or indirect role cycles. |
| `build_privilege_matrix` | Compute effective role-to-object privilege matrix after applying grants and revokes. |
| `generate_least_priv_diff` | Emit concrete `REVOKE` / scoped `GRANT` remediation SQL for high-risk findings. |
| `summarize_role_risk` | Rank roles by blast radius, destructive privileges, and delegation exposure. |

## CLI Usage / 命令行用法

```bash
python -m src.sql_grant_auditor --list-tools
python -m src.sql_grant_auditor --tool audit_sql_grants --args '{"sql": "GRANT ALL PRIVILEGES ON orders.* TO PUBLIC WITH GRANT OPTION;"}'
```

## Python API Example / Python API 示例

```python
from src import PLUGIN_ID, handle_tool

ddl = """
CREATE ROLE app_reader;
GRANT SELECT, DELETE ON billing.invoices TO app_reader;
GRANT ALL PRIVILEGES ON *.* TO PUBLIC WITH GRANT OPTION;
"""

res = handle_tool("audit_sql_grants", {"sql": ddl})
assert res["ok"] is True
print(PLUGIN_ID, res["result"]["score"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
