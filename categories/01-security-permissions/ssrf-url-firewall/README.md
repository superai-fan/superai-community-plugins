# SSRF URL & Hostname Firewall / SSRF URL 与主机名防火墙

Pure-Python 3.12 stdlib offline SSRF URL, IP obfuscation, and egress policy validator.
纯 Python 3.12 标准库离线 SSRF URL、混淆 IP 识别与出站白名单防火墙插件。

- Homepage: <https://superai.fan/plugins/ssrf-url-firewall>
- License: MIT

## Features / 核心功能

- **Obfuscated IP Canonicalization**: Parses decimal integers, hexadecimal, octal dotted quads, shortened IPv4 forms, and IPv6-mapped IPv4 literals using stdlib `ipaddress` with zero network resolution.
  **混淆 IP 规范化**：纯离线解析十进制整数、十六进制、八进制、简写 IPv4 与 IPv6 映射地址。
- **SSRF Risk Detection**: Flags prohibited schemes (`file`, `gopher`, `dict`, `ftp`, `javascript`, `data`), userinfo `@` spoofing, backslash confusion, loopback/private/link-local/metadata addresses, and cloud metadata hostnames.
  **SSRF 风险检测**：识别危险协议、用户信息欺骗、反斜杠混淆及回环、内网、链路本地与云元数据目标。
- **Policy Gate Evaluation**: Evaluates URLs against explicit host allowlists, denylists, port caps, and HTTPS-only egress rules.
  **出站策略门禁**：支持主机白名单、黑名单、端口约束与强制 HTTPS 策略判定。
- **Batch Auditing & Policy Templates**: Audits URL lists in bulk and outputs reusable policy templates for strict, webhook, and docs profiles.
  **批量审计与策略模板**：支持批量 URL 核验并生成多场景安全策略模板。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `inspect_url` | Parse and inspect a URL for scheme, userinfo, obfuscated IP, and SSRF risks. |
| `evaluate_ssrf_policy` | Evaluate a URL against an egress allowlist/denylist/port/HTTPS policy. |
| `normalize_ip_literal` | Normalize decimal, hex, octal, short IPv4, or IPv6-mapped literals safely offline. |
| `check_batch_urls` | Evaluate a batch of URLs and summarize allow/block counts. |
| `generate_policy_template` | Generate a recommended SSRF egress policy template for a profile. |

## CLI Usage / 命令行用法

```bash
python -m src.ssrf_url_firewall --list-tools
python -m src.ssrf_url_firewall --tool inspect_url --args '{"url": "https://api.example.com/v1/items"}'
```

## Python API Example / Python 调用示例

```python
from src.ssrf_url_firewall import handle_tool

out = handle_tool("evaluate_ssrf_policy", {
    "url": "https://api.example.com/v1/hook",
    "policy": {"allowed_hosts": ["*.example.com"], "require_https": True},
})
print(out["ok"], out["result"]["decision"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
