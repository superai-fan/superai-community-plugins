# Webhook Signature & Replay Guard Kit (`superai-webhook-sig-verify`)

Pure Python 3.12 standard-library toolkit for webhook authenticity verification. Uses `hmac.compare_digest` for constant-time checks, supports zero-downtime dual-secret rotation, detects replay attacks over a sliding nonce window, and canonicalizes HTTP headers deterministically.

基于 Python 3.12 纯标准库的 Webhook 签名验签与防重放套件，采用 `hmac.compare_digest` 常量时间比对，支持双密钥无感轮换、重放窗口检测与请求头规范化。

## MCP Tools / 工具清单

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `sign_webhook_payload` | Generate an HMAC-SHA256 timestamped webhook signature header | 生成带时间戳的 HMAC-SHA256 Webhook 签名头 |
| `verify_webhook_signature` | Verify webhook signature across rotating secrets with skew tolerance | 使用双密钥轮换与时间偏移窗口校验 Webhook 签名 |
| `check_replay_nonces` | Inspect a batch of deliveries against a replay-guard TTL window | 在防重放 TTL 窗口内检测重复 Nonce 与过期投递 |
| `canonicalize_headers` | Canonicalize and digest a selected subset of HTTP headers | 规范化并哈希指定 HTTP 请求头集合以消除代理差异 |

## CLI Usage / 命令行用法

```bash
python -m src.webhook_sig_verify --list-tools

python -m src.webhook_sig_verify --tool sign_webhook_payload --args '{"payload":"{\"event\":\"ping\"}","secret":"demo-signing-key-alpha","timestamp":"2026-06-25T10:00:00Z"}'
```

## License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
