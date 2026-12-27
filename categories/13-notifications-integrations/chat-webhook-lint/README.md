# Chat Bot Payload & Rate-Limit Linter (`superai-chat-webhook-lint`)

Pure Python 3.12 standard-library linter and simulator for IM bot webhook payloads. Checks byte/character/button limits across profiles, flags `@all` mention-storm abuse, simulates per-second and per-minute rate quotas, and splits oversized messages cleanly without external network calls.

基于 Python 3.12 纯标准库的群机器人消息载荷与频控体检器，支持多平台字节/字符/按钮配额校验、@所有人 刷屏检测、速率配额仿真与超长消息安全分片。

## MCP Tools / 工具清单

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `lint_bot_payload` | Validate markdown/card payloads against profile byte, char, URL, and element limits | 校验机器人载荷是否超出平台字节、字符、链接与按钮限制 |
| `detect_mention_storm` | Detect excessive `@all`/`@here`/`@user` mention abuse and emit safe neutralized text | 检测 `@all`/`@here` 刷屏滥用并生成降噪脱敏文本 |
| `simulate_rate_quota` | Simulate burst webhook sends against per-minute/per-second quota limits | 模拟突发消息在每分钟/每秒配额下的通过、限流与建议间隔 |
| `split_bot_message` | Split oversized markdown payloads respecting UTF-8 byte limits and line boundaries | 按 UTF-8 字节上限与行边界安全拆分超长机器人消息 |

## CLI Usage / 命令行用法

```bash
python -m src.chat_webhook_lint --list-tools

python -m src.chat_webhook_lint --tool lint_bot_payload --args '{"profile":"feishu_bot","text":"Deploy complete: https://status.example.test/releases/v2"}'
```

## License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
