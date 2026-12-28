# OAuth Device Flow Simulator / OAuth 设备授权流模拟器

Offline RFC 8628 OAuth 2.0 Device Authorization Grant validator and polling simulator built with pure Python 3.12 stdlib (zero network calls).

纯 Python 3.12 标准库实现的离线 RFC 8628 OAuth 2.0 设备授权流校验与轮询仿真工具，零网络调用。

## Features / 核心特性

- **RFC 8628 authorization payloads / 标准授权载荷生成**: Generates demo `device_code`, ambiguous-char-free `user_code` (`BCDFGHJKLMNPQRSTVWXZ`), `verification_uri`, `expires_in`, and `interval`.
- **User code validation / 用户码格式校验**: Checks hyphenated formatting, allowed alphabet, entropy bits, and case-normalization rules.
- **Polling state-machine simulator / 轮询状态机仿真**: Replays client poll timestamps handling `authorization_pending`, `slow_down` (+5s increment), `expired`, `access_denied`, and grant approval.
- **Configuration auditing / 配置安全审计**: Flags HTTPS violations, excessive expiry windows, too-short polling intervals, and missing user-code entropy.
- **Markdown timeline export / 时序导出**: Renders readable polling traces and verdicts in Markdown.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `generate_device_auth` | Create a demo RFC 8628 device authorization response payload. | 生成示例 RFC 8628 设备授权响应载荷。 |
| `validate_user_code` | Validate user-code charset, grouping, and estimated entropy bits. | 校验用户码字符集、分组格式与估算熵值。 |
| `simulate_device_polling` | Replay client poll attempts honoring interval, slow_down, and expiry. | 仿真客户端轮询、退避加时与过期判定。 |
| `audit_device_flow_config` | Audit device-flow security parameters and verification URLs. | 审计设备授权流安全参数与验证地址。 |
| `render_flow_markdown` | Export the simulated polling trace as a Markdown table. | 导出 Markdown 格式轮询轨迹报告。 |

## CLI Usage / 命令行用法

```text
python src/oauth_device_flow.py --list-tools
python src/oauth_device_flow.py --tool validate_user_code --args '{"user_code":"BCDF-GHJK"}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

res = handle_tool("validate_user_code", {"user_code": "BCDF-GHJK"})
print(res["ok"], res["result"]["valid"], res["result"]["entropy_bits"])
```

## License / 开源协议

MIT License - Copyright (c) 2026 SuperAI Open-Source Community.
