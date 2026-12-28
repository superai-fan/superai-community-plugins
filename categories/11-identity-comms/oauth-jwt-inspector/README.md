# OAuth JWT Inspector / OAuth JWT 离线审计器

Offline, pure-Python JWT decoder, claims auditor, HS256 verifier (via stdlib `hmac`), and security checklist linter.

离线纯 Python JWT 解析与安全审计工具，支持 base64url 解码、标准声明审计、HS256 验签与安全风险检查清单审查。

## Features / 核心特性

- **Strict Base64URL Decoder**: Decodes compact JWS headers and payloads with segment count, UTF-8, and JSON object validation.
- **Claims Auditor**: Checks `exp`, `nbf`, `iat`, `aud`, `iss`, `sub`, and `jti` with configurable clock skew leeway and reference timestamp.
- **HS256 Verifier**: Verifies HMAC-SHA256 signatures using constant-time `hmac.compare_digest` and rejects `alg=none` or algorithm mismatches.
- **Security Checklist Linter**: Flags missing expiration, excessive TTL, risky remote header parameters (`jku`, `x5u`, `jwk`), sensitive claim keys, and weak secret lengths.

## Tool Specs (MCP / DSH / SuperAI)

| Tool Name | Description |
| --- | --- |
| `decode_jwt` | Decode JWT header, payload, and formatted UTC timestamps offline. |
| `audit_jwt_claims` | Audit `exp`, `nbf`, `iat`, `aud`, and `iss` claims against reference time and policy. |
| `verify_hs256_jwt` | Verify an HS256 JWT signature using stdlib `hmac` with optional claims audit. |
| `lint_jwt_security` | Run an offline security checklist over JWT header, payload, and lifetime. |

## CLI Usage / 命令行用法

```bash
python -m src.oauth_jwt_inspector --list-tools
python -m src.oauth_jwt_inspector --tool decode_jwt --args '{"token":"<header>.<payload>.<signature>"}'
```

## Python API Example

```python
from src import handle_tool

res = handle_tool(
    "audit_jwt_claims",
    {
        "token": "<jwt>",
        "now": 1700000000,
        "expected_issuer": "https://auth.example.com",
    },
)
```

## Links & License

- Homepage: https://superai.fan/plugins/oauth-jwt-inspector
- Community: https://github.com/superai-fan
- License: MIT
