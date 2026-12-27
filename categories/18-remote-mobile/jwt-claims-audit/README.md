# jwt-claims-audit

**Offline JWT Header & Claims Policy Auditor / 离线 JWT 头部与声明合规审计器**

Pure Python 3.12 stdlib plugin with its own self-contained RFC 4648 base64url codec (no `base64` decode calls, no secret keys, no network access). Decodes JWT header and payload segments offline and audits algorithms (`alg: none`), remote-header injection (`jku`/`x5u`/`jwk`), `exp`/`nbf`/`iat`/`iss`/`aud` claims, token lifetime limits, and plaintext sensitive fields.

纯 Python 3.12 标准库插件：内置独立 RFC 4648 base64url 编解码器（不调用 `base64` 解码函数、不保存任何密钥、不发起网络请求），支持离线解码 JWT 头部与载荷并审计 `alg: none`、危险头部参数、时间声明、有效期上限及明文敏感字段。

## Tools / 工具清单

| Tool | Description (EN / ZH) |
| --- | --- |
| `decode_jwt_offline` | Safely decode JWT header and payload JSON segments offline without verifying or requiring keys. / 离线安全解码 JWT 头部与载荷 JSON，不要求也不保存密钥。 |
| `audit_jwt_policy` | Audit a JWT token against algorithm allow-lists, expected `iss`/`aud`, clock skew, TTL caps, and PII hygiene. / 按算法白名单、`iss`/`aud`、时钟偏移、有效期上限与敏感字段规范审计 JWT。 |
| `compare_jwt_tokens` | Diff header and claim changes between two JWT tokens (e.g., before/after refresh or scope migration). / 比对两枚 JWT 的头部与声明差异，便于排查续签或权限变更。 |
| `build_unsigned_test_jwt` | Build a clearly marked unsigned synthetic JWT for offline policy unit testing. / 生成显式标记未签名的测试用合成 JWT，用于离线策略单测。 |

## CLI Usage / 命令行用法

```bash
python -m src.jwt_claims_audit --list-tools

python -m src.jwt_claims_audit --tool build_unsigned_test_jwt --args '{"header":{"alg":"ES256","typ":"JWT"},"claims":{"iss":"https://auth.example.test","aud":"api.example.test","sub":"user-1","iat":1700000000,"exp":1700001800}}'
```

## Testing / 测试

```bash
python -m pytest -q
```
