# Cryptographic Policy Linter / 密码学配置合规审计器

Pure-Python 3.12 stdlib offline cryptographic configuration, TLS cipher suite, KDF, and key-policy linter.
纯 Python 3.12 标准库离线密码学配置、TLS 加密套件、KDF 与密钥策略合规审计插件。

- Homepage: <https://superai.fan/plugins/crypto-policy-lint>
- License: MIT

## Features / 核心功能

- **TLS Protocol & Cipher Audit**: Flags TLS 1.0/1.1, SSLv3, RC4, DES/3DES, NULL/EXPORT/ANON ciphers, CBC mode, and missing Forward Secrecy (ECDHE/TLS 1.3).
  **TLS 协议与套件审计**：拦截 TLS 1.0/1.1、SSLv3、RC4、3DES、NULL/EXPORT/ANON 套件及缺失前向保密的配置。
- **Hash, Cipher Mode & KDF Linting**: Detects MD5, SHA-1, ECB mode, unauthenticated AES-CBC, weak PBKDF2 iterations, low scrypt/Argon2 cost parameters, and static salts.
  **哈希、对称模式与 KDF 审计**：检测 MD5、SHA-1、ECB、弱 PBKDF2 迭代次数与低强度 KDF 参数。
- **Key Size & Asymmetric Policy**: Audits RSA, DSA, ECDSA, Ed25519, DH, and symmetric AES key lengths against NIST/OWASP-style baselines.
  **密钥长度合规检查**：对照现代基线评估 RSA/DSA/ECDSA/Ed25519/DH 与 AES 密钥强度。
- **Compliance Scoring & Upgrades**: Evaluates full crypto profiles (0-100, grade A+ to F) and emits concrete modern replacement recommendations.
  **合规评分与升级指引**：输出综合评分、等级与推荐现代替代方案。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `audit_tls_ciphers` | Audit TLS minimum version and cipher suite list for weak algorithms and PFS. |
| `audit_hash_and_kdf` | Audit hash, MAC, symmetric mode, and password KDF parameter settings. |
| `audit_key_policy` | Audit asymmetric and symmetric key algorithms and sizes. |
| `evaluate_crypto_profile` | Evaluate a combined TLS + hash/KDF + key configuration profile. |
| `suggest_upgrades` | Map legacy algorithm names to recommended modern replacements. |

## CLI Usage / 命令行用法

```bash
python -m src.crypto_policy_lint --list-tools
python -m src.crypto_policy_lint --tool suggest_upgrades --args '{"algorithms": ["MD5", "DES", "RSA-1024"]}'
```

## Python API Example / Python 调用示例

```python
from src.crypto_policy_lint import handle_tool

out = handle_tool("audit_hash_and_kdf", {
    "hashes": ["SHA-256"],
    "ciphers": ["AES-256-GCM"],
    "kdf": {"algorithm": "pbkdf2", "iterations": 600000, "hash": "sha256"},
})
print(out["ok"], out["result"]["verdict"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
