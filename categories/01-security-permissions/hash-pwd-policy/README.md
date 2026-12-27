# Password Strength & KDF Policy Auditor / 密码强度与 KDF 策略审计器

Pure-Python 3.12 stdlib offline password-strength estimator and KDF configuration policy auditor.
纯 Python 3.12 标准库离线密码强度评估与 KDF 策略合规审计插件。

- Homepage: <https://superai.fan/plugins/hash-pwd-policy>
- License: MIT

## Features / 核心功能

- **Entropy & Pattern Analysis**: Combines Shannon entropy and character-pool diversity with penalties for keyboard walks (`qwerty`, `asdf`), sequential runs (`1234`, `abcd`), repeated characters, year suffixes, and built-in weak-word matches.
  **熵值与模式分析**：结合香农熵与字符集多样性，检测键盘连击、顺序序列、重复字符、年份后缀与常见弱词。
- **KDF Cost Parameter Audit**: Validates `Argon2id`, `scrypt`, `PBKDF2`, and rejects raw hashes (`md5`, `sha1`, `sha256`) or missing/static salts.
  **KDF 参数合规审计**：校验 `Argon2id`/`scrypt`/`PBKDF2` 成本参数，拦截裸哈希与缺失/固定盐值。
- **Policy Baseline Evaluation**: Audits organization password policies against modern length-first guidance (NIST SP 800-63B-style), avoiding counterproductive mandatory rotation.
  **策略基线评估**：对照现代长度优先原则审计口令策略，并提示过度复杂规则与强制周期更换问题。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `score_password_strength` | Estimate entropy, pattern penalties, strength band, and crack-resistance tier. |
| `audit_kdf_config` | Audit Argon2id, scrypt, or PBKDF2 hashing parameters and salt hygiene. |
| `audit_password_policy` | Audit an application password policy configuration object. |
| `check_batch_strength` | Score a batch of candidate passwords without echoing plaintext values. |
| `recommend_policy_baseline` | Return recommended password & KDF baselines for a tier (`standard`/`high`/`critical`). |

## CLI Usage / 命令行用法

```bash
python -m src.hash_pwd_policy --list-tools
python -m src.hash_pwd_policy --tool recommend_policy_baseline --args '{"tier": "high"}'
```

## Python API Example / Python 调用示例

```python
from src.hash_pwd_policy import handle_tool

out = handle_tool("audit_kdf_config", {
    "algorithm": "argon2id",
    "memory_kib": 65536,
    "time_cost": 3,
    "parallelism": 1,
    "salt_bytes": 16,
})
print(out["ok"], out["result"]["verdict"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
