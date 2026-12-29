# Webhook Subscription Lifecycle / Webhook 订阅状态机与握手校验

Pure-Python 3.12 stdlib validator for webhook subscription state machines, constant-time verification challenges, OAuth refresh windows, and resubscribe recovery checklists.
纯 Python 3.12 标准库 Webhook 订阅生命周期状态机、挑战握手恒定时间核对、OAuth 续期窗口校验与重订阅恢复清单工具。

- Homepage: <https://superai.fan/plugins/webhook-oauth-kit>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Deterministic Lifecycle State Machine**: Validates transitions across `draft`, `pending_challenge`, `active`, `paused`, `degraded`, `expired_auth`, `disabled`, and `deleted`.
  **确定性生命周期状态机**：校验各状态与事件组合的合法转移路径。
- **Constant-Time Challenge Handshake**: Compares echoed challenge strings via `hmac.compare_digest` with configurable TTL anti-replay bounds.
  **恒定时间挑战握手**：防止时序泄露并校验挑战有效期。
- **OAuth Refresh Window Audit**: Flags `refresh_due` and `expired` access windows and missing refresh grants before webhooks silently fail.
  **OAuth 续期窗口审计**：提前预警即将过期或不可自动续期的凭据窗口。
- **Health Audit & Resubscribe Checklist**: Validates HTTPS endpoints, event lists, failure streaks, and renders prioritized recovery checklists.
  **健康检查与恢复清单**：生成结构化排查结果与 Markdown 重订阅清单。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `validate_subscription_transition` | Validate a webhook subscription lifecycle state transition. |
| `verify_challenge_handshake` | Compare echoed verification challenge in constant time with TTL check. |
| `audit_oauth_window` | Evaluate OAuth expiry and proactive refresh window health. |
| `audit_subscription_record` | Audit full subscription metadata (HTTPS, events, state, failures, auth). |
| `generate_resubscribe_checklist` | Generate a prioritized Markdown recovery/resubscribe checklist. |

## CLI Usage / 命令行用法

```bash
python -m src.webhook_oauth_kit --list-tools
python -m src.webhook_oauth_kit --tool validate_subscription_transition --args '{"current_state": "pending_challenge", "event": "challenge_verified"}'
```

## Python API Example / Python 调用示例

```python
from src.webhook_oauth_kit import handle_tool

out = handle_tool("validate_subscription_transition", {"current_state": "pending_challenge", "event": "challenge_verified"})
print(out["ok"], out["result"]["next_state"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
