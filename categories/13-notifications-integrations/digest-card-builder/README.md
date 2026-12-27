# Multi-Platform Digest Card Builder (`superai-digest-card-builder`)

Pure Python 3.12 standard-library compiler that converts a unified notification card AST into multiple messaging card formats with safe URL validation and deterministic character-limit truncation.

基于 Python 3.12 纯标准库的多平台富文本通知卡片编译器，支持将统一卡片 AST 编译为多种消息格式，并内置安全链接校验与字数截断控制。

## Supported Output Targets / 支持的输出格式

- `adaptive_card` — Adaptive Card v1.5 JSON
- `block_kit` — Block-style rich layout JSON
- `feishu_card` — Feishu interactive card JSON
- `dingtalk_card` — DingTalk ActionCard / Markdown JSON
- `markdown` — Portable Markdown digest
- `plain_text` — Compact plain-text fallback

## MCP Tools / 工具清单

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `build_card_ast` | Validate and normalize inputs into a canonical card AST | 校验并规范化输入为统一卡片 AST |
| `compile_card` | Compile a card AST into one target format with truncation | 将卡片 AST 编译为指定平台格式并执行截断 |
| `compile_card_bundle` | Compile a card AST into multiple formats at once | 批量编译卡片 AST 为多平台载荷包 |
| `audit_card_limits` | Audit a card AST against all platform length and count limits | 审计卡片对各平台长度与元素数量的兼容性 |

## CLI Usage / 命令行用法

```bash
python -m src.digest_card_builder --list-tools

python -m src.digest_card_builder --tool compile_card --args '{"target":"feishu_card","card":{"title":"Daily Release Digest","theme":"info","summary":"All 4 services deployed cleanly.","facts":[{"label":"Window","value":"2026-06-15"}],"actions":[{"label":"View Report","url":"https://status.example.test/digest/1"}]}}'
```

## License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
