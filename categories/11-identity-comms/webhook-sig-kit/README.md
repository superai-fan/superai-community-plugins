# Webhook Signature Kit / Webhook 签名验签工具包

Pure-Python 3.12 stdlib offline toolkit for signing, verifying, inspecting, and rotating Webhook HMAC signatures.
纯 Python 3.12 标准库离线 Webhook HMAC 签名、验签、格式审查与密钥轮换工具包。

- Homepage: <https://superai.fan/plugins/webhook-sig-kit>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Constant-Time HMAC Signing & Verification**: Supports `sha256` and `sha512` using `hmac.compare_digest` with zero network calls.
  **恒定时间 HMAC 签名验签**：支持 `sha256` 与 `sha512`，使用恒定时间比较防止时序侧信道。
- **Multi-Scheme Header Support**: Handles raw hex digests, algorithm-prefixed headers (`sha256=...`), and timestamped replay-safe headers (`t=...,v1=...`).
  **多格式签名头支持**：兼容纯十六进制摘要、算法前缀格式与带时间戳防重放格式。
- **Anti-Replay Window Enforcement**: Validates past age limits and future clock skew tolerances.
  **防重放时间窗口校验**：同时检查过期时间上限与未来时钟偏移容忍度。
- **Key Rotation & Test Vectors**: Supports dual/multi-key verification (`active`, `retiring`, `revoked`) and generates canonical deterministic test vectors.
  **密钥轮换与测试向量**：支持多密钥平滑轮换状态标注并生成可复现的联调测试向量。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `sign_webhook` | Sign a raw webhook payload using `raw`, `prefixed`, or `timestamped` HMAC scheme. |
| `verify_webhook` | Verify a webhook signature in constant time with optional anti-replay window checks. |
| `verify_with_rotation` | Verify a signature across active/retiring keys during key rotation. |
| `inspect_signature_header` | Parse and lint a webhook signature header structure without knowing the key. |
| `generate_test_vectors` | Generate canonical valid, expired, skewed, tampered, and rotation test vectors. |

## CLI Usage / 命令行用法

```bash
python -m src.webhook_sig_kit --list-tools
python -m src.webhook_sig_kit --tool sign_webhook --args '{"payload": "{\"event\":\"ping\"}", "signing_key": "demo-signing-key-unit-test-only"}'
```

## Python API Example / Python 调用示例

```python
from src.webhook_sig_kit import handle_tool

signed = handle_tool("sign_webhook", {"payload": "hello", "signing_key": "demo-signing-key-unit-test-only"})
print(signed["ok"], signed["result"]["signature_header"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
