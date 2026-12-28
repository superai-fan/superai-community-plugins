# OIDC Token Policy Auditor / OIDC 令牌策略合规审计器

Pure-Python 3.12 stdlib offline OIDC and OAuth token-lifecycle policy auditor.
纯 Python 3.12 标准库离线 OIDC 与 OAuth 令牌生命周期策略审计插件。

- Homepage: <https://superai.fan/plugins/oidc-token-policy>
- License: MIT

## Features / 核心功能

- **Token Lifetime Audit**: Evaluates access, ID, refresh, and auth-code TTLs against security ceilings for `public`, `confidential`, and `machine` profiles.
  **令牌生命周期核验**：按客户端类型评估访问、身份、刷新与授权码 TTL 上限。
- **Rotation, PKCE & Audience Rules**: Verifies refresh-token rotation with reuse detection, sender-constrained or S256 PKCE enforcement, explicit `aud`/`iss` binding, and bounded clock skew.
  **轮换、PKCE 与受众绑定**：检查刷新轮换与复用检测、S256 PKCE、受众/签发方校验与时钟偏移上限。
- **Revocation Readiness**: Audits revocation endpoint, back-channel logout, JWKS cache TTL, and introspection hygiene.
  **吊销就绪度审计**：校验吊销接口、后端登出、JWKS 缓存时限与内省策略。
- **ID Token Claim Checks**: Evaluates OIDC ID token claim dictionaries for `iss`, `sub`, `aud`, `exp`, `iat`, `nonce`, and `azp` compliance.
  **ID Token 声明检查**：校验核心 OIDC 声明完整度与重放防护参数。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `audit_token_policy` | Run comprehensive audit on an OIDC/OAuth token-lifecycle policy object. |
| `check_token_lifetimes` | Evaluate access, ID, refresh, and auth-code TTLs against a client profile. |
| `audit_revocation_setup` | Audit revocation, back-channel logout, and JWKS cache settings. |
| `evaluate_id_token_claims` | Validate OIDC ID token claims including `nonce`, `aud`, `azp`, and TTL. |
| `recommend_oidc_baseline` | Return a hardened OIDC token policy baseline for a tier. |

## CLI Usage / 命令行用法

```bash
python -m src.oidc_token_policy --list-tools
python -m src.oidc_token_policy --tool recommend_oidc_baseline --args '{"tier": "high_security"}'
```

## Python API Example / Python 调用示例

```python
from src.oidc_token_policy import handle_tool

out = handle_tool("check_token_lifetimes", {
    "client_type": "public",
    "access_ttl_seconds": 900,
    "id_ttl_seconds": 900,
    "refresh_ttl_seconds": 604800,
    "auth_code_ttl_seconds": 60,
})
print(out["ok"], out["result"]["verdict"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
