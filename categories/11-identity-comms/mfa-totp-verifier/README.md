# MFA HOTP & TOTP Verifier / MFA HOTP/TOTP 验证器

Pure-Python 3.12 stdlib offline RFC 4226 HOTP and RFC 6238 TOTP generator, constant-time verifier, `otpauth://` URI toolkit, and hashed backup-code checker.
纯 Python 3.12 标准库离线 RFC 4226 HOTP / RFC 6238 TOTP 生成校验、`otpauth://` URI 工具与哈希恢复码校验器。

- Homepage: <https://superai.fan/plugins/mfa-totp-verifier>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **RFC 4226 HOTP & RFC 6238 TOTP**: Supports `sha1`, `sha256`, and `sha512` with 6-8 digit dynamic codes and zero network calls.
  **标准 HOTP / TOTP 实现**：支持 `sha1`/`sha256`/`sha512` 与 6-8 位动态口令，完全离线执行。
- **Constant-Time Verification & Anti-Replay**: Checks codes across configurable skew windows using `hmac.compare_digest` and flags reused time steps.
  **恒定时间校验与防重放**：在可配置偏移窗口内安全比对并识别重复使用的时间步。
- **`otpauth://` URI Builder & Parser**: Generates and validates enrollment URIs for both `totp` and `hotp` authenticators.
  **`otpauth://` URI 解析与构建**：生成与校验标准双因素绑定 URI。
- **Hashed Backup-Code Checker**: Normalizes recovery codes, compares SHA-256 digests in constant time, and enforces single-use redemption.
  **恢复码单次校验**：规范化输入并以 SHA-256 摘要恒定时间比对，防止重复核销。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `generate_hotp` | Compute an RFC 4226 HOTP code for a Base32 key and counter. |
| `generate_totp` | Compute an RFC 6238 TOTP code and remaining validity seconds. |
| `verify_totp` | Verify a TOTP code in constant time with drift window and replay detection. |
| `build_or_parse_otpauth` | Build or parse/validate an `otpauth://` enrollment URI. |
| `verify_backup_code` | Verify a recovery code against SHA-256 hashes with single-use enforcement. |

## CLI Usage / 命令行用法

```bash
python -m src.mfa_totp_verifier --list-tools
python -m src.mfa_totp_verifier --tool generate_totp --args '{"key_b32": "JBSWY3DPEHPK3PXP", "timestamp": 1735200000}'
```

## Python API Example / Python 调用示例

```python
import base64
from src.mfa_totp_verifier import handle_tool

demo_key = base64.b32encode(b"demo-mfa-key-local-12").decode("ascii").rstrip("=")
out = handle_tool("generate_totp", {"key_b32": demo_key, "timestamp": 1735200000})
print(out["ok"], out["result"]["code"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
