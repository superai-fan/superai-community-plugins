# OIDC & SAML Claim Mapper / OIDC/SAML 身份声明映射器

Pure-Python 3.12 stdlib offline validator, normalizer, tenant allowlist gate, and group-to-role mapper for OIDC and SAML identity claims.
纯 Python 3.12 标准库离线 OIDC/SAML 身份声明校验、规范化、租户白名单裁决与组到角色映射工具。

- Homepage: <https://superai.fan/plugins/oidc-claim-mapper>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **OIDC Discovery Document Audit**: Checks required endpoints, HTTPS scheme enforcement, signing algorithms (flagging `none` and `HS*` risks), and PKCE `S256` support.
  **OIDC 发现文档审计**：校验必要端点、HTTPS 强约束、签名算法安全性及 PKCE `S256` 支持。
- **Claim Window Validation**: Verifies `iss`, `sub`, `aud`, `exp`, `nbf`, `iat`, clock skew tolerance, and `email_verified` requirements.
  **声明有效性校验**：核对签发者、受众、主体与时间窗，支持时钟偏移容忍及邮箱验证状态检查。
- **Cross-Provider Profile Normalization**: Maps provider-specific claim schemas (`generic`, `workspace`, `entra`, `okta`, `saml`) plus custom field maps into one canonical user profile.
  **多源身份规范化**：将不同 IdP 的声明字段（含 SAML 属性 URI）映射为统一用户画像。
- **Tenant Allowlist & Role Mapping**: Applies tenant/domain allowlists, deny rules, and group/claim-to-role mapping with full audit explanations.
  **租户白名单与角色映射**：执行租户/邮箱域名准入与组到角色映射，并输出完整的命中规则解释。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `validate_discovery_doc` | Validate OIDC discovery JSON metadata and security posture. |
| `validate_claims` | Validate identity claim fields (`iss`, `sub`, `aud`, `exp`, `nbf`, `email_verified`). |
| `normalize_identity_profile` | Normalize provider-specific OIDC/SAML claims into a canonical profile. |
| `map_groups_to_roles` | Enforce tenant/domain allowlists and map groups/claims to application roles. |
| `simulate_sso_onboarding` | Run end-to-end claim validation, normalization, allowlist gate, and role mapping. |

## CLI Usage / 命令行用法

```bash
python -m src.oidc_claim_mapper --list-tools
python -m src.oidc_claim_mapper --tool normalize_identity_profile --args '{"provider": "workspace", "claims": {"sub": "u-1", "email": "alice@example.com", "hd": "example.com"}}'
```

## Python API Example / Python 调用示例

```python
from src.oidc_claim_mapper import handle_tool

out = handle_tool(
    "normalize_identity_profile",
    {"provider": "workspace", "claims": {"sub": "u-1", "email": "alice@example.com", "name": "Alice", "hd": "example.com"}},
)
print(out["ok"], out["result"]["profile"]["tenant_id"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
