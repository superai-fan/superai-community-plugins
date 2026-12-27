# LAN QR Remote UI / 离线局域网二维码远程面板

- **Plugin ID**: `superai-lan-qr-remote-ui`
- **Category**: `远程与移动端`
- **Execution Mode**: `local_bridge`
- **Compatibility**: `superai`, `mcp`, `dsh`
- **Homepage**: [https://superai.fan/plugins/lan-qr-remote-ui](https://superai.fan/plugins/lan-qr-remote-ui)

## Overview / 概述

**LAN QR Remote UI** is an offline generator for mobile-friendly remote-control status dashboards, inline SVG pairing QR codes (ISO/IEC 18004 byte mode, ECC Level L, pure Python), and stateless HMAC-SHA256 pairing token TTL validation. It opens zero sockets, runs no HTTP server, embeds no external assets, and contains no hardcoded LAN IP addresses.

**离线局域网二维码远程面板**是一款纯 Python 3.12 标准库离线生成工具，提供适配移动端的自包含远程状态面板 HTML、纯 Python 内联 SVG 配对二维码（字节模式、L 级纠错）以及无状态 HMAC-SHA256 配对令牌签发与 TTL 校验。零网络套接字、零外链资源、零硬编码局域网 IP。

## Tools / 工具列表

| Tool Name | Purpose |
|---|---|
| `generate_pairing_qr` | Generate an inline SVG QR code and matrix metadata for a pairing URI or short text. |
| `issue_pairing_token` | Issue a signed stateless pairing token with TTL expiration and optional device binding. |
| `validate_pairing_token` | Verify token HMAC signature, expiry timestamp, and optional bound device ID. |
| `render_remote_dashboard` | Render a self-contained mobile HTML status dashboard with inline CSS and inline SVG QR. |

## CLI Usage / 命令行用法

```bash
python src/lan_qr_remote_ui.py --list-tools
python src/lan_qr_remote_ui.py --tool generate_pairing_qr --args '{"payload":"https://superai.fan/plugins/lan-qr-remote-ui"}'
```

## Python API / Python 调用示例

```python
from src.lan_qr_remote_ui import handle_tool

tok = handle_tool(
    "issue_pairing_token",
    {"endpoint": "https://host.example.test/pair", "secret": "demo-signing-key", "ttl_seconds": 300},
)
print(tok["result"]["pairing_uri"])
```

## License / 许可证

MIT License. Maintained by the [SuperAI Open-Source Community](https://github.com/superai-fan) ([https://superai.fan](https://superai.fan)).
