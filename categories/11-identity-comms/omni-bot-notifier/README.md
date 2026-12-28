# Omni Bot Notifier / 多渠道机器人通知构建器

Offline, zero-network notification payload builder and HMAC-SHA256 signer for generic Webhook, Feishu, DingTalk, WeCom, and Bot channels.

离线、零网络调用的多渠道通知载荷构建与 HMAC-SHA256 签名工具，适配通用 Webhook、飞书、钉钉、企业微信与 Bot 消息格式。

## Features / 核心特性

- **Multi-Channel Payloads**: Standardized builder for `generic`, `feishu`, `dingtalk`, `wecom`, and `bot` message envelopes.
- **HMAC-SHA256 Signing**: Produces Feishu timestamped base64 signatures, DingTalk signed query parameters, and `sha256=` webhook header signatures using stdlib `hmac`.
- **Safe Markdown Truncation**: UTF-8 byte-budget truncation that avoids cutting multibyte characters and auto-closes open fenced code blocks.
- **Pluggable Transport (Dry-Run Default)**: Zero network imports; dispatches through caller-supplied or in-memory dry-run handlers for auditing and unit testing.

## Tool Specs (MCP / DSH / SuperAI)

| Tool Name | Description |
| --- | --- |
| `build_notification_payload` | Build a formatted notification payload for a target channel with severity badges and safe Markdown truncation. |
| `sign_notification` | Compute an HMAC-SHA256 signature envelope for Feishu, DingTalk, WeCom, Bot, or generic Webhook delivery. |
| `dispatch_dry_run` | Assemble signed headers, validated HTTPS target URL, and payload into a pluggable dry-run dispatch record. |

## CLI Usage / 命令行用法

```bash
python -m src.omni_bot_notifier --list-tools
python -m src.omni_bot_notifier --tool build_notification_payload --args '{"channel":"feishu","title":"Deploy Done","markdown":"Release v1.0 succeeded"}'
```

## Python API Example

```python
from src import handle_tool

res = handle_tool(
    "dispatch_dry_run",
    {
        "channel": "dingtalk",
        "title": "Latency Alert",
        "markdown": "Service p99 exceeded 500ms.",
        "severity": "warning",
        "webhook_url": "https://hooks.example.com/bot/alert",
        "timestamp": 1700000000,
    },
)
assert res["ok"] is True
```

## Links & License

- Homepage: https://superai.fan/plugins/omni-bot-notifier
- Community: https://github.com/superai-fan
- License: MIT
