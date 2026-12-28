# JWT & JWKS Offline Verifier / JWT 与 JWKS 离线验证审计器

Pure-Python 3.12 stdlib offline JWT/JWS (HS256/HS384/HS512) and JWKS key-set inspector, verifier, and security auditor.
纯 Python 3.12 标准库离线 JWT/JWS（HS256/HS384/HS512）与 JWKS 密钥集解码、验签与安全审计插件。

- Homepage: <https://superai.fan/plugins/jwt-jwks-verifier>
- License: MIT

## Features / 核心功能

- **JWT/JWS Decoding & Structure Audit**: Safely parses Base64URL header, payload, and signature segments, flagging malformed tokens, missing `kid`, or `alg=none` downgrade risks.
  **JWT 结构解析与风险检查**：安全解析 Base64URL 头部、载荷与签名段，识别缺失 `kid` 与 `alg=none` 降级攻击。
- **Constant-Time HS256/384/512 Verification**: Verifies HMAC signatures using `hmac.compare_digest` with algorithm allow-listing and key-length warnings.
  **恒定时间 HMAC 验签**：基于 `hmac.compare_digest` 校验 HS256/384/512 签名，支持算法白名单与弱密钥告警。
- **Claim Validation**: Validates `exp`, `nbf`, `iat`, `iss`, `aud`, and `sub` with configurable clock skew and maximum token lifetime checks.
  **声明合规校验**：检查 `exp`、`nbf`、`iat`、`iss`、`aud` 与最大有效期，支持时钟偏移容忍。
- **JWKS Hygiene & Rotation Audit**: Audits RSA/EC/OKP/oct key sets for duplicate `kid`, weak key sizes, missing `use`/`alg`, exposed private fields, and rotation readiness.
  **JWKS 密钥轮换审计**：检测重复 `kid`、弱密钥长度、私钥字段泄露、缺失 `use`/`alg` 与多密钥轮换状态。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `decode_jwt` | Decode JWT header/payload offline and flag structural security warnings. |
| `verify_jwt_hs` | Verify HS256/HS384/HS512 token signature with constant-time compare and claim checks. |
| `validate_claims` | Validate JWT claims (`exp`, `nbf`, `iat`, `iss`, `aud`, `max_ttl_seconds`). |
| `audit_jwks` | Audit a JWKS JSON object for key rotation, weak parameters, and private key leaks. |
| `sign_jwt_hs` | Create a deterministic HS256/HS384/HS512 test token offline. |

## CLI Usage / 命令行用法

```bash
python -m src.jwt_jwks_verifier --list-tools
python -m src.jwt_jwks_verifier --tool audit_jwks --args '{"jwks": {"keys": []}}'
```

## Python API Example / Python 调用示例

```python
from src.jwt_jwks_verifier import handle_tool

signed = handle_tool("sign_jwt_hs", {
    "payload": {"sub": "user-1", "iss": "https://example.com", "exp": 2000000000},
    "secret": "demo-signing-key-with-sufficient-entropy-0123456789",
    "alg": "HS256",
})
verified = handle_tool("verify_jwt_hs", {
    "token": signed["result"]["token"],
    "secret": "demo-signing-key-with-sufficient-entropy-0123456789",
    "now": 1900000000,
    "issuer": "https://example.com",
})
print(verified["ok"], verified["result"]["valid"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
