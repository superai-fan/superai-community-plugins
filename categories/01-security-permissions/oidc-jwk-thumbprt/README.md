# RFC 7638 JWK Thumbprint & JWKS Auditor / RFC 7638 JWK 指纹与 JWKS 审计器

Pure Python 3.12 standard-library RFC 7638 JWK Thumbprint (`SHA-256` / `base64url`) calculator and RFC 7517 JWKS validator. Canonicalizes public `RSA`, `EC`, and `OKP` JWKs, rejects private key material, detects duplicate `kid` or weak parameters, and diffs JWKS rotations. Zero network calls.

纯 Python 3.12 标准库实现的 RFC 7638 JWK 指纹（`SHA-256`/`base64url`）计算器与 RFC 7517 JWKS 校验器：规范化 `RSA`/`EC`/`OKP` 公钥、拒绝私钥字段、检测重复 `kid` 与弱参数并对比轮换差异，零网络调用。

## Features / 核心功能

- **RFC 7638 Thumbprint (S256)**: Compute canonical lexicographically sorted JSON representation and base64url-encoded SHA-256 thumbprint for `RSA`, `EC`, and `OKP` public JWKs.
- **Public-Key-Only Enforcement**: Explicitly reject any JWK carrying private key parameters (`d`, `p`, `q`, `dp`, `dq`, `qi`, `oth`).
- **JWKS Hygiene Audit**: Detect duplicate `kid` values, duplicate thumbprints, weak RSA modulus sizes, deprecated curves, and mismatched `use`/`alg`.
- **Rotation Diffing**: Compare old vs. new JWKS documents to verify safe key additions, overlapping rollover, and clean retirements.
- **KID Lookup & Verify**: Match a token header `kid` or expected thumbprint against a JWKS set deterministically.

## Tools / 工具列表

| Tool | Description (EN / ZH) |
| --- | --- |
| `compute_jwk_thumbprint` | Compute RFC 7638 S256 thumbprint for a public JWK / 计算公钥 JWK 的 RFC 7638 指纹 |
| `validate_jwks` | Audit a JWKS for private leaks, dup kids, weak params / 校验 JWKS 安全性与规范性 |
| `diff_jwks_rotation` | Compare old vs. new JWKS for safe key rollover / 对比新旧 JWKS 轮换差异 |
| `find_jwk` | Locate a matching public JWK by `kid` or thumbprint / 按 `kid` 或指纹查找公钥 |
| `canonicalize_jwk` | Return exact RFC 7638 canonical JSON string / 输出 RFC 7638 规范化 JSON 字符串 |

## CLI Usage / 命令行用法

```bash
python -m src.oidc_jwk_thumbprt --list-tools
python -m src.oidc_jwk_thumbprt --tool compute_jwk_thumbprint --args '{"jwk":{"kty":"OKP","crv":"Ed25519","x":"11qYAYKxCrfVS_7TyWQHOg7hcvPapiMlrwIaaPcHURo"}}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

jwk = {"kty": "OKP", "crv": "Ed25519", "x": "11qYAYKxCrfVS_7TyWQHOg7hcvPapiMlrwIaaPcHURo"}
res = handle_tool("compute_jwk_thumbprint", {"jwk": jwk})
print(res["ok"], res["result"]["thumbprint"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
