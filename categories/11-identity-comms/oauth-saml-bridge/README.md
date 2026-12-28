# SAML-to-OIDC Migration Planner / SAML 转 OIDC 声明迁移规划器

Offline SAML-to-OIDC federation claim-migration planner built with pure Python 3.12 stdlib (zero network calls).

纯 Python 3.12 标准库实现的离线 SAML 到 OIDC 联邦声明迁移规划工具，零网络调用。

## Features / 核心特性

- **Standard claim translation / 标准声明映射**: Converts legacy SAML OID/friendly assertion attribute dicts into standard OIDC claim dicts (`sub`, `email`, `name`, `given_name`, `family_name`, `groups`, `preferred_username`).
- **Role parity verification / 角色一致性测试**: Compares effective app roles computed from SAML assertions vs migrated OIDC claims across test personas.
- **Unmapped gap auditing / 未映射缺口审计**: Reports custom attributes, multi-value collisions, and missing required OIDC scopes.
- **Migration checklist generator / 迁移清单生成**: Produces a phased cutover checklist tailored to discovered gaps.
- **Markdown plan export / 报告导出**: Exports clean attribute-mapping tables and parity scorecards.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `map_saml_to_oidc` | Translate SAML attribute dicts into standard OIDC claims using mappings. | 将 SAML 属性字典按规则转换为标准 OIDC 声明。 |
| `verify_role_parity` | Verify effective role parity across personas between SAML and OIDC. | 对比测试账号在 SAML 与 OIDC 下的角色一致性。 |
| `audit_unmapped_attributes` | Flag unmapped SAML attributes, missing `sub`, and scope gaps. | 识别未映射属性、缺失 `sub` 与 scope 缺口。 |
| `generate_migration_checklist` | Build a phased SAML-to-OIDC cutover checklist from audit results. | 基于审计结果生成分阶段联邦切换清单。 |
| `render_migration_markdown` | Export a concise Markdown claim-mapping and parity report. | 输出简洁的 Markdown 声明映射与一致性报告。 |

## CLI Usage / 命令行用法

```text
python src/oauth_saml_bridge.py --list-tools
python src/oauth_saml_bridge.py --tool map_saml_to_oidc --args '{"attributes":{"urn:oid:0.9.2342.19200300.100.1.3":"alice@example.com"}}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

res = handle_tool(
    "map_saml_to_oidc",
    {"attributes": {"urn:oid:0.9.2342.19200300.100.1.3": "alice@example.com", "NameID": "u-1001"}},
)
print(res["ok"], res["result"]["oidc_claims"])
```

## License / 开源协议

MIT License - Copyright (c) 2026 SuperAI Open-Source Community.
